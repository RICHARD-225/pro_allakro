"""
Contrôle de cohérence des chiffres de la base : chaque règle financière est recalculée indépendamment (sommes ORM)
et comparée aux valeurs enregistrées et à celles du tableau de bord. Échoue (code de sortie 1) à la première série d'écarts.

    python manage.py verifier_coherence

Règles contrôlées (refonte client) : montant d'un travail = quantité × prix ; plafond du bloc respecté (cumul du mois
par bloc, activité et unité ≤ superficie ou plants) ; un paiement de campement valide a UNE dépense de même montant, date
et campement, un paiement annulé n'en a aucune ; payé d'un campement ≤ son dû ; achats = dépense unique du montant
versé ; stock = somme des mouvements et jamais négatif ; tableau de bord = sommes recalculées, répartitions = total.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Sum
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.core import formats
from apps.accounts.models import Utilisateur
from apps.achats.models import AchatParticulier
from apps.exploitation.models import Travail
from apps.core.models import Campement
from apps.finances import campements as regles_campements
from apps.finances.models import CategorieDepense, Depense, PaiementCampement
from apps.finances.tableau_de_bord import TableauDeBordView, periodes_disponibles
from apps.core.utils import parse_periode
from apps.stock.models import MouvementStock, Produit, stock_expression

ZERO = Decimal('0')
CENT = Decimal('0.01')


def somme(queryset, champ):
    return queryset.aggregate(total=Sum(champ))['total'] or ZERO


class Command(BaseCommand):
    help = "Vérifie la cohérence des chiffres (travaux, rémunérations, paiements, dépenses, achats, stock, tableau de bord)."

    def handle(self, *args, **options):
        self.erreurs = []
        self.controles = 0
        self.verifier_travaux()
        self.verifier_paiements_campement()
        self.verifier_depenses()
        self.verifier_achats()
        self.verifier_stock()
        self.verifier_clotures()
        self.verifier_tableau_de_bord()
        if self.erreurs:
            for erreur in self.erreurs:
                self.stdout.write(self.style.ERROR(f'  ✗ {erreur}'))
            raise CommandError(f'{len(self.erreurs)} incohérence(s) sur {self.controles} contrôles.')
        self.stdout.write(self.style.SUCCESS(f'Cohérence vérifiée : {self.controles} contrôles, aucune incohérence.'))

    # ------------------------------------------------------------------
    def verifie(self, condition, message):
        self.controles += 1
        if not condition:
            self.erreurs.append(message)

    def egal(self, a, b, message):
        self.verifie(Decimal(str(a)).quantize(CENT) == Decimal(str(b)).quantize(CENT), f'{message} : {a} ≠ {b}')

    # ------------------------------------------------------------------
    def verifier_travaux(self):
        from apps.exploitation import plafonds
        groupes = {}
        for travail in Travail.objects.select_related('type_travail', 'bloc'):
            nom = f'Travail #{travail.pk} ({travail.activite_libelle} {travail.bloc.nom})'
            self.egal(travail.montant_total, (travail.quantite * travail.prix_unitaire).quantize(CENT), f'{nom} : montant ≠ quantité × prix')
            if travail.statut != Travail.Statut.ANNULE and travail.unite in plafonds.UNITES_SAISIE:
                cle = (travail.bloc_id, travail.type_travail_id, travail.activite_autre, travail.unite,
                       travail.date_travail.year, travail.date_travail.month)
                groupes.setdefault(cle, [travail.bloc, ZERO])
                groupes[cle][1] += travail.quantite
        for (_, _, _, unite, annee, mois), (bloc, total) in groupes.items():
            if plafonds.capacite(bloc, unite) is None:  # kg, jours, m², litre : pas de plafond
                continue
            self.verifie(total <= plafonds.capacite(bloc, unite),
                         f'Plafond dépassé : {bloc.nom} {mois:02d}/{annee} ({total} {unite} > {plafonds.capacite(bloc, unite)})')

    def verifier_paiements_campement(self):
        """
        Paiements de campement et travaux (17 nov. 2026) : une dépense par travail valide (même montant, date, bloc),
        aucune pour un travail annulé ni pour un paiement ; jamais plus payé que dû.
        """
        from apps.core.models import Campement
        from apps.exploitation.models import Travail
        from apps.finances import campements as regles
        from apps.finances.models import PaiementCampement
        self.verifie(not PaiementCampement.objects.filter(depense__isnull=False).exists(), 'Paiement de campement avec une dépense (ancien fonctionnement)')
        for travail in Travail.objects.select_related('depense'):
            depense = getattr(travail, 'depense', None)
            nom = f'Travail #{travail.pk}'
            if travail.statut == Travail.Statut.ANNULE:
                self.verifie(depense is None, f'{nom} annulé mais sa dépense existe encore')
                continue
            self.verifie(depense is not None, f'{nom} sans dépense')
            if depense is not None:
                self.egal(depense.montant_total, travail.montant_total, f'{nom} : dépense ≠ montant du travail')
                self.verifie(depense.date_depense == travail.date_travail, f'{nom} : date de la dépense ≠ date du travail')
                self.verifie(depense.bloc_id == travail.bloc_id, f'{nom} : bloc de la dépense ≠ bloc du travail')
        for campement in Campement.objects.filter(paiements_campement__isnull=False).distinct():
            self.verifie(regles.paye(campement) <= regles.du(campement),
                         f'Campement {campement.nom} : payé ({regles.paye(campement)}) supérieur au dû ({regles.du(campement)})')
        orphelines = Depense.objects.filter(categorie__code=CategorieDepense.CODE_TRAVAUX, travail__isnull=True).count()
        self.verifie(orphelines == 0, f'{orphelines} dépense(s) de travaux sans travail')
        # Paiement à la saisie : il vaut ses travaux valides, et ceux-ci sont « Payée »
        for paiement in PaiementCampement.objects.filter(annule=False, travaux_saisie__isnull=False).distinct():
            valides = paiement.travaux_saisie.exclude(statut=Travail.Statut.ANNULE)
            self.egal(paiement.montant, valides.aggregate(t=Sum('montant_total'))['t'] or 0,
                      f'Paiement {paiement.numero} à la saisie ≠ montant de ses travaux')
            self.verifie(not Depense.objects.filter(travail__in=valides).exclude(statut=Depense.Statut.PAYEE).exists(),
                         f'Paiement {paiement.numero} à la saisie : un de ses travaux n’est pas « Payée »')

    def verifier_depenses(self):
        for depense in Depense.objects.select_related('categorie'):
            if depense.categorie.code in (CategorieDepense.CODE_TRAVAUX, CategorieDepense.CODE_ACHAT_PARTICULIERS):
                continue
            self.verifie(depense.statut == Depense.Statut.PAYEE, f'Dépense #{depense.pk} saisie à la main : statut {depense.statut}, attendu PAYEE')
            self.verifie(depense.montant_total > 0, f'Dépense #{depense.pk} : montant nul')

    def verifier_achats(self):
        for achat in AchatParticulier.objects.select_related('depense'):
            nom = f'Achat {achat.reference}'
            self.egal(achat.montant_total, (achat.poids * achat.prix_unitaire).quantize(CENT), f'{nom} : montant ≠ poids × prix')
            paye = somme(achat.paiements.all(), 'montant')
            self.verifie(paye <= achat.montant_total, f'{nom} : versé ({paye}) > montant ({achat.montant_total})')
            depense = achat.depense
            if paye <= 0:
                self.verifie(depense is None, f"{nom} : rien n'a été versé mais une dépense existe")
                continue
            # La dépense de l'achat ne porte que ce qui a été versé au vendeur
            self.verifie(depense is not None, f'{nom} sans dépense alors que {formats.fcfa(paye)} ont été versés')
            if depense is not None:
                self.egal(depense.montant_total, paye, f'{nom} : dépense ≠ montant versé')
                attendu = Depense.Statut.PAYEE if paye >= achat.montant_total else Depense.Statut.AVANCE
                self.verifie(depense.statut == attendu, f'{nom} : statut de la dépense {depense.statut}, attendu {attendu}')

        orphelines = Depense.objects.filter(categorie__code=CategorieDepense.CODE_ACHAT_PARTICULIERS, achat_particulier__isnull=True).count()
        self.verifie(orphelines == 0, f"{orphelines} dépense(s) d'achat sans achat")

    def verifier_clotures(self):
        """Un mois clôturé doit toujours donner les chiffres figés à la clôture (aucune écriture n'a pu le modifier)."""
        from apps.finances.clotures import resume_periode
        from apps.finances.models import ClotureMensuelle
        cles = ('totalDepenses', 'depensesPayees', 'depensesAvances', 'remunerationDuee', 'remunerationPayee', 'resteAPayer',
                'nbTravaux', 'montantTravaux', 'achatsParticuliers', 'nbAchats')
        for cloture in ClotureMensuelle.objects.filter(cloturee=True):
            actuel = resume_periode(cloture.periode)['kpis']
            for cle in cles:
                self.egal(actuel[cle], cloture.resume['kpis'][cle], f'Mois clôturé {cloture.periode} : {cle} différent de la clôture')

    def verifier_stock(self):
        for produit in Produit.objects.avec_stock():
            attendu = sum((m.quantite_signee for m in MouvementStock.objects.filter(produit=produit)), ZERO)
            self.egal(produit.stock_calcule, attendu, f'Stock du produit {produit.nom} ≠ somme des mouvements')
            self.verifie(produit.stock_calcule >= 0, f'Stock négatif pour {produit.nom} : {produit.stock_calcule}')
        # Le stock se tient par campement (21 nov. 2026) : jamais négatif dans un campement
        for ligne in (MouvementStock.objects.values('produit__nom', 'campement__nom').annotate(stock=stock_expression())):
            self.verifie(ligne['stock'] >= 0, f"Stock négatif pour {ligne['produit__nom']} à {ligne['campement__nom']} : {ligne['stock']}")

    def verifier_tableau_de_bord(self):
        compte = Utilisateur.objects.select_related('role').order_by('id').first()
        if compte is None:
            return
        fabrique = APIRequestFactory()
        for periode in periodes_disponibles():
            requete = fabrique.get('/api/tableau-de-bord/', {'periode': periode})
            force_authenticate(requete, user=compte)
            reponse = TableauDeBordView.as_view()(requete)
            self.verifie(reponse.status_code == 200, f'Tableau de bord {periode} : HTTP {reponse.status_code}')
            if reponse.status_code != 200:
                continue
            donnees = reponse.data
            kpis = donnees['kpis']
            debut, fin = parse_periode(periode)
            nom = f'Tableau de bord {periode}'

            depenses = Depense.objects.filter(date_depense__range=(debut, fin))
            total = somme(depenses, 'montant_total')
            self.egal(kpis['totalDepenses'], total, f'{nom} : total des dépenses')
            self.egal(kpis['depensesPayees'], somme(depenses.filter(statut='PAYEE'), 'montant_total'), f'{nom} : dépenses payées')
            self.egal(kpis['depensesAvances'], somme(depenses.filter(statut='AVANCE'), 'montant_total'), f'{nom} : avances')
            for cle in ('depensesParCategorie', 'depensesParCampement', 'depensesParActivite'):
                self.egal(sum((Decimal(str(ligne['value'])) for ligne in donnees[cle]), ZERO), total, f'{nom} : {cle} ≠ total des dépenses')

            travaux = Travail.objects.exclude(statut='ANNULE').filter(date_travail__range=(debut, fin))
            due = somme(travaux, 'montant_total')
            payee = somme(PaiementCampement.objects.filter(annule=False, date_paiement__range=(debut, fin)), 'montant')
            # Reste recalculé ici indépendamment : tout le dû jusqu'à la fin du mois moins tous les paiements jusque-là
            reste = (somme(Travail.objects.exclude(statut='ANNULE').filter(date_travail__lte=fin), 'montant_total')
                     - somme(PaiementCampement.objects.filter(annule=False, date_paiement__lte=fin), 'montant'))
            self.egal(kpis['remunerationDuee'], due, f'{nom} : travaux dus')
            self.egal(kpis['remunerationPayee'], payee, f'{nom} : payé aux campements')
            self.egal(kpis['resteAPayer'], reste, f'{nom} : reste à payer (mois précédents compris)')
            # Le bilan (état des campements) donne le même reste que le tableau de bord
            etat = sum((regles_campements.situation(c, periode)['reste'] for c in Campement.objects.all()), ZERO)
            self.egal(kpis['resteAPayer'], etat, f'{nom} : reste du tableau de bord ≠ reste du bilan')

            self.verifie(kpis['nbTravaux'] == travaux.count(), f'{nom} : nombre de travaux')
            self.egal(kpis['montantTravaux'], somme(travaux, 'montant_total'), f'{nom} : montant des travaux')
            achats = AchatParticulier.objects.filter(date_achat__range=(debut, fin))
            self.egal(kpis['achatsParticuliers'], somme(achats, 'montant_total'), f'{nom} : achats aux particuliers')

        produits = Produit.objects.filter(actif=True).avec_stock()
        self.egal(sum((p.stock_calcule * p.prix_unitaire for p in produits), ZERO),
                  Decimal(str(self._kpi_stock(fabrique, compte))), 'Valeur du stock du tableau de bord')

    def _kpi_stock(self, fabrique, compte):
        requete = fabrique.get('/api/tableau-de-bord/')
        force_authenticate(requete, user=compte)
        return TableauDeBordView.as_view()(requete).data['kpis']['valeurStock']
