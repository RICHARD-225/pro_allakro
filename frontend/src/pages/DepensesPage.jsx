import { useState, useEffect } from 'react';
import { Wallet, Plus, CheckCircle2, Hourglass, ArrowUpRight } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import PageHeader from '@/components/PageHeader';
import RowActions from '@/components/RowActions';
import CampementFiltre from '@/components/CampementFiltre';
import { DataTable, Button, ErrorState, FiltrePeriode, Select, KpiGrid } from '@/components/ui';
import { PERIODE_DU_MOIS, libellePlage, periodeActive, periodePourDate, plagePeriode, erreurPeriode } from '@/components/ui/FiltrePeriode';
import { compterFiltres } from '@/components/ui/Filtres';
import { useToast } from '@/contexts/ToastContext';
import DepenseFormulaire, { TOUS_LES_CAMPEMENTS } from '@/pages/depenses/DepenseFormulaire';
import { colonnesDepenses, pageSource } from '@/pages/depenses/colonnes';
import { useSuppression } from '@/hooks/useSuppression';
import { useListeServeur } from '@/hooks/useListeServeur';
import { depensesService, campementsService, categoriesDepensesService, paiementsCampementService, achatsParticuliersService } from '@/services';
import { formatFCFA, formatNumber } from '@/utils/format';
import { showServerErrors, today } from '@/utils/errors';
import { RUBRIQUES, STATUT_DEPENSE_LABELS } from '@/constants';

const emptyForm = () => ({
  designation: '', categorie: '', rubrique: 'PLANTATION', quantite: '1', unite: '', prix_unitaire: '', campement_id: '',
  date: today(), numero_justificatif: '', observation: '',
});


export default function DepensesPage() {
  const navigate = useNavigate();
  const [campements, setCampements] = useState([]);
  const [categories, setCategories] = useState([]);
  const [error, setError] = useState(false);
  const [filterCategorie, setFilterCategorie] = useState('');
  const [filterStatut, setFilterStatut] = useState('');
  const [periode, setPeriode] = useState(PERIODE_DU_MOIS);
  const [filtreCampement, setFiltreCampement] = useState('');
  const [filtreRubrique, setFiltreRubrique] = useState('');
  const [edition, setEdition] = useState(null); // null fermé · 'nouvelle' · dépense modifiée
  const [form, setForm] = useState(emptyForm);
  const [formErrors, setFormErrors] = useState({});
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const enModification = edition && edition !== 'nouvelle';

  useEffect(() => {
    Promise.all([campementsService.getAll(), categoriesDepensesService.getAll()])
      .then(([c, cat]) => {
        setCampements(c);
        setCategories(cat);
      })
      .catch(() => setError(true));
  }, []);

  // Liste paginée par le serveur : page, recherche, tri, filtres et indicateurs de TOUTES les lignes filtrées
  const periodeInvalide = Boolean(erreurPeriode(periode));
  const { lignes, totaux, serveur, chargement: loading, erreur, recharger } = useListeServeur({
    charger: (p) => depensesService.page(p),
    totaux: (p) => depensesService.totaux(p),
    filtres: {
      categorie_id: filterCategorie, statut: filterStatut, campement_id: filtreCampement, rubrique: filtreRubrique, ...plagePeriode(periode),
    },
    actif: !periodeInvalide,
  });
  useEffect(() => { if (erreur) setError(true); }, [erreur]);

  const { demander, dialogue } = useSuppression({
    supprimer: (row) => depensesService.remove(row.id),
    apres: () => recharger(),
    message: (row) => `Supprimer la dépense « ${row.designation} » (${formatFCFA(row.montant_total)}) ? Cette action est irréversible.`,
    succes: () => 'Dépense supprimée',
  });

  // Supprimer une dépense automatique agit sur sa source : un paiement de campement est annulé (il reste dans l'historique),
  // un achat est supprimé avec ses règlements. Toujours après confirmation.
  const { demander: demanderSuppressionSource, dialogue: dialogueSource } = useSuppression({
    supprimer: (row) => (row.origine?.type === 'CAMPEMENT'
      ? paiementsCampementService.annuler(row.origine.id, 'Dépense supprimée')
      : achatsParticuliersService.remove(row.origine.id)),
    apres: () => recharger(),
    titre: 'Supprimer la dépense',
    libelleBouton: 'Supprimer la dépense',
    message: (row) => (row.origine?.type === 'CAMPEMENT'
      ? `Cette dépense est le paiement ${row.origine.reference} versé à ${row.origine.beneficiaire_nom || 'le responsable'} (${formatFCFA(row.montant_total)}). `
        + "La supprimer annule ce paiement : il reste dans l'historique, marqué « annulé », et le reste à payer du campement augmente d'autant."
      : `Cette dépense est l'achat ${row.origine?.reference} (${formatFCFA(row.montant_total)}). `
        + 'La supprimer supprime aussi cet achat et ses règlements. Cette action est irréversible.'),
    succes: () => 'Dépense supprimée',
  });

  const totalDepenses = totaux?.total ?? 0;
  const depensesPayees = totaux?.payees ?? 0;
  const nonPayees = totalDepenses - depensesPayees;

  // Un seul formulaire pour tout : dépense de la plantation ou prévision, pour un campement ou pour tous, ou modification
  const ouvrir = (depense = null) => {
    setForm(depense
      ? {
        designation: depense.designation, categorie: depense.categorie, rubrique: depense.rubrique || 'PLANTATION',
        quantite: String(Number(depense.quantite)),
        unite: depense.unite || '', prix_unitaire: String(Number(depense.prix_unitaire)),
        campement_id: depense.campement_id ?? TOUS_LES_CAMPEMENTS, date: depense.date,
        numero_justificatif: depense.numero_justificatif || '', observation: depense.observation || '',
      }
      : emptyForm());
    setFormErrors({});
    setEdition(depense || 'nouvelle');
  };

  const validate = () => {
    const errs = {};
    if (!form.designation.trim()) errs.designation = 'La désignation est obligatoire';
    if (!form.categorie.trim()) errs.categorie = 'La catégorie est obligatoire';
    if (!(Number(form.quantite) > 0)) errs.quantite = 'La quantité doit être supérieure à 0';
    if (!(Number(form.prix_unitaire) > 0)) errs.prix_unitaire = 'Le prix doit être supérieur à 0';
    if (!form.date) errs.date = 'La date est obligatoire';
    else if (form.date > today()) errs.date = 'La date ne peut pas être dans le futur';
    if (!form.campement_id) errs.campement_id = 'Choisissez le campement';
    setFormErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleSubmit = async () => {
    if (!validate()) return;
    setSaving(true);
    const payload = {
      designation: form.designation.trim(),
      categorie_libelle: form.categorie.trim(),
      categorie_rubrique: form.rubrique || 'PLANTATION',  // pour une catégorie nouvelle ; une catégorie existante garde la sienne
      quantite: Number(form.quantite),
      unite: form.unite,
      prix_unitaire: Number(form.prix_unitaire),
      campement_id: form.campement_id === TOUS_LES_CAMPEMENTS ? null : form.campement_id,
      date: form.date,
      numero_justificatif: form.numero_justificatif.trim(),
      observation: form.observation.trim(),
    };
    try {
      enModification ? await depensesService.update(edition.id, payload) : await depensesService.create(payload);
      // Dépense d'un mois passé : la liste passe à ce mois-là pour la montrer
      setPeriode((p) => periodePourDate(form.date, p));
      recharger();
      categoriesDepensesService.getAll().then(setCategories).catch(() => {});
      setEdition(null);
      const nature = form.rubrique === 'PREVISIONS' ? 'Prévision' : 'Dépense';
      toast.success(enModification ? `${nature} modifiée` : `${nature} enregistrée`);
    } catch (err) {
      showServerErrors(err, { setFormErrors, toast });
    } finally {
      setSaving(false);
    }
  };

  const columns = colonnesDepenses;

  // Une dépense issue d'un achat ou d'un paiement de campement se modifie depuis sa source
  const ActionsCell = ({ row }) => {
    if (row.origine?.type === 'TRAVAIL') {
      // Un travail se modifie, s'annule ou se supprime depuis Travaux : sa dépense suit
      return (
        <div className="flex items-center justify-end" onClick={(e) => e.stopPropagation()}>
          <Link to="/travaux" title="Se gère depuis Travaux"
            className="inline-flex items-center gap-0.5 rounded-lg px-2 py-1 text-xs font-medium text-forest-700 hover:bg-forest-50">
            Travail <ArrowUpRight size={13} />
          </Link>
        </div>
      );
    }
    if (!row.modifiable) {
      const paiement = row.origine?.type === 'CAMPEMENT';
      return (
        <div className="flex items-center justify-end gap-1" onClick={(e) => e.stopPropagation()}>
          <Link to={pageSource(row)}
            title={paiement ? 'Se gère depuis le Bilan mensuel' : 'Se modifie depuis Achats particuliers'}
            className="inline-flex items-center gap-0.5 rounded-lg px-2 py-1 text-xs font-medium text-forest-700 hover:bg-forest-50">
            {paiement ? 'Paiement' : 'Achat'} <ArrowUpRight size={13} />
          </Link>
          <RowActions onDelete={() => demanderSuppressionSource(row)} />
        </div>
      );
    }
    return <RowActions onEdit={() => ouvrir(row)} onDelete={() => demander(row)} />;
  };

  // Clic sur une ligne : formulaire de modification, sinon la page d'origine (paiement de campement, achat)
  const ouvrirLigne = (row) => (row.modifiable ? ouvrir(row) : navigate(pageSource(row)));

  if (error) return <ErrorState onRetry={() => window.location.reload()} />;

  return (
    <div className="space-y-4 sm:space-y-5">
      <PageHeader
        title="Dépenses"
        subtitle="Travaux des campements, achats, charges et prévisions"
        icon={Wallet}
        actions={(
          <>
            <Button size="sm" onClick={() => ouvrir()}><Plus size={16} /> Nouvelle dépense</Button>
          </>
        )}
      />

      <KpiGrid items={[
        { label: 'Total dépenses', value: formatNumber(totalDepenses), unit: 'FCFA', icon: Wallet, accent: 'forest',
          hint: libellePlage(periode) || undefined },
        { label: 'Payées', value: formatNumber(depensesPayees), unit: 'FCFA', icon: CheckCircle2, accent: 'leaf' },
        { label: 'Pas encore payées', value: formatNumber(nonPayees), unit: 'FCFA', icon: Hourglass, accent: 'earth' },
      ]} />

      <DataTable
        columns={columns}
        data={lignes}
        serveur={serveur}
        loading={loading}
        searchPlaceholder="Rechercher une dépense..."
        onRowClick={ouvrirLigne}
        actions={ActionsCell}
        filters={(
          <>
            <Select
              value={filterCategorie}
              onChange={(e) => setFilterCategorie(e.target.value)}
              options={categories.map((c) => ({ value: c.id, label: c.libelle }))}
              placeholder="Catégorie" emptyLabel="Toutes les catégories"
              className="w-full sm:w-40"
            />
            <FiltrePeriode value={periode} onChange={setPeriode} />
            <Select
              value={filterStatut}
              onChange={(e) => setFilterStatut(e.target.value)}
              options={Object.entries(STATUT_DEPENSE_LABELS).map(([value, label]) => ({ value, label }))}
              placeholder="Statut" emptyLabel="Tous les statuts"
              className="w-full sm:w-40"
            />
            <Select
              value={filtreRubrique}
              onChange={(e) => setFiltreRubrique(e.target.value)}
              options={RUBRIQUES}
              placeholder="Rubrique" emptyLabel="Dépenses et prévisions"
              className="w-full sm:w-44"
            />
            <CampementFiltre campements={campements} value={filtreCampement} onChange={setFiltreCampement} />
          </>
        )}
        filtersActive={compterFiltres(filterCategorie, filterStatut, filtreCampement, filtreRubrique) + (periodeActive(periode) ? 1 : 0)}
        onResetFilters={() => {
          setFilterCategorie(''); setFilterStatut(''); setFiltreCampement(''); setFiltreRubrique(''); setPeriode(PERIODE_DU_MOIS);
        }}
        emptyTitle={periode.mode ? 'Aucune dépense sur cette période' : 'Aucune dépense'}
        emptyAction={<Button size="sm" onClick={() => ouvrir()}><Plus size={14} /> Nouvelle dépense</Button>}
      />
      {dialogue}
      {dialogueSource}

      <DepenseFormulaire
        edition={edition} enModification={enModification} form={form} setForm={setForm} formErrors={formErrors}
        saving={saving} onClose={() => setEdition(null)} onSubmit={handleSubmit} categories={categories} campements={campements}
      />
    </div>
  );
}
