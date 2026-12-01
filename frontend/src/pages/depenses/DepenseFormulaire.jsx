import { useEffect, useState } from 'react';
import { Autocomplete, Button, Input, Modal, PlusDOptions, Select } from '@/components/ui';
import { normaliser } from '@/components/ui/Autocomplete';
import { depensesService } from '@/services';
import { today } from '@/utils/errors';
import { formatFCFA } from '@/utils/format';
import { UNITES, parUnite } from '@/utils/unites';
import { RUBRIQUES } from '@/constants';

const nombre = (v) => (v === '' || v == null ? 0 : Number(v));
export const TOUS_LES_CAMPEMENTS = 'TOUS';

function Etape({ titre, children }) {
  return (
    <fieldset className="space-y-3">
      <legend className="mb-1 text-xs font-semibold text-forest-700">{titre}</legend>
      {children}
    </fieldset>
  );
}

/**
 * Le seul formulaire de la page Dépenses (27 nov. 2026) : toutes les dépenses se gèrent ensemble (salaires, matériel, loyer,
 * carburant…), pour un campement ou pour tous d'un coup. Trois étapes dans l'ordre : 1. quoi (catégorie, désignation) ;
 * 2. combien (quantité × prix = montant) ; 3. où et quand. Pas de bouton « prévision » : la rubrique du rapport vient de la
 * catégorie (rappelée sous le champ) ; seule une catégorie nouvelle demande dans quelle rubrique la ranger.
 */
export default function DepenseFormulaire({ edition, enModification, form, setForm, formErrors, saving, onClose, onSubmit, categories, campements }) {
  const [anciennes, setAnciennes] = useState([]);
  useEffect(() => {
    if (edition) depensesService.designations().then(setAnciennes).catch(() => setAnciennes([]));
  }, [edition]);

  const rubrique = form.rubrique || 'PLANTATION';
  const prevision = rubrique === 'PREVISIONS';
  const libelleRubrique = RUBRIQUES.find((r) => r.value === rubrique)?.label || '';
  const proposees = categories.filter((c) => c.actif && !c.systeme).map((c) => c.libelle);
  const categorieConnue = categories.find((c) => normaliser(c.libelle) === normaliser(form.categorie || ''));
  const categorieNouvelle = Boolean(form.categorie?.trim()) && !categorieConnue;
  const maj = (patch) => setForm((f) => ({ ...f, ...patch }));
  // Une catégorie existante impose sa rubrique ; une catégorie nouvelle repart de « Dépenses plantation » (modifiable)
  const choisirCategorie = (texte) => {
    const connue = categories.find((c) => normaliser(c.libelle) === normaliser(texte));
    if (connue && !connue.systeme) maj({ categorie: texte, rubrique: connue.rubrique });
    else maj({ categorie: texte, ...(categorieConnue ? { rubrique: 'PLANTATION' } : {}) });
  };
  const choisirDesignation = (texte) => {
    const connue = !enModification && anciennes.find((a) => normaliser(a.designation) === normaliser(texte));
    if (!connue) { maj({ designation: texte }); return; }
    const categorie = form.categorie || connue.categorie;
    const deLaListe = categories.find((c) => normaliser(c.libelle) === normaliser(categorie));
    maj({
      designation: texte, categorie, unite: form.unite || connue.unite, ...(!form.categorie && deLaListe ? { rubrique: deLaListe.rubrique } : {}),
      prix_unitaire: form.prix_unitaire || (connue.prix_unitaire ? String(connue.prix_unitaire) : ''),
    });
  };

  const montant = nombre(form.quantite) * nombre(form.prix_unitaire);
  const unite = form.unite ? parUnite(form.unite) : 'unité';
  const erreurQuantite = form.quantite !== '' && !(nombre(form.quantite) > 0) ? 'La quantité doit être supérieure à 0.' : '';
  const erreurPrix = form.prix_unitaire !== '' && !(nombre(form.prix_unitaire) > 0) ? 'Le prix doit être supérieur à 0.' : '';
  const optionsCampements = [
    { value: TOUS_LES_CAMPEMENTS, label: 'Tous les campements (une seule dépense)' },
    ...campements.filter((c) => c.actif !== false || c.id === form.campement_id).map((c) => ({ value: c.id, label: c.nom })),
  ];

  return (
    <Modal
      open={!!edition}
      onClose={() => onClose()}
      title={enModification ? 'Modifier la dépense' : 'Nouvelle dépense'}
      footer={
        <>
          <span className="mr-auto text-sm font-semibold tabular-nums text-ink-800" data-testid="depense-montant">
            Montant : {formatFCFA(montant)}
          </span>
          <Button variant="outline" onClick={() => onClose()}>Annuler</Button>
          <Button onClick={onSubmit} loading={saving}>Enregistrer</Button>
        </>
      }
    >
      <div className="space-y-5">
        <Etape titre="1 · Quoi">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Autocomplete label="Catégorie" required value={form.categorie} onChange={choisirCategorie}
              suggestions={proposees} placeholder="Ex : Salaires, Carburant, Loyer"
              libelleNouveau="Nouvelle catégorie" error={formErrors.categorie || formErrors.categorie_id}
              hint={categorieConnue ? `Rubrique du rapport : ${libelleRubrique}` : undefined} />
            <Autocomplete label="Désignation" required value={form.designation} onChange={choisirDesignation}
              suggestions={anciennes.map((a) => a.designation)} placeholder={prevision ? 'Ex : Carburant des véhicules' : "Ex : Salaire du chef d'équipe"}
              libelleNouveau="Nouvelle désignation" error={formErrors.designation} />
          </div>
          {categorieNouvelle && (
            <Select label="Rubrique du rapport du mois (catégorie nouvelle)" value={rubrique} options={RUBRIQUES}
              onChange={(e) => maj({ rubrique: e.target.value })} />
          )}
        </Etape>

        <Etape titre="2 · Combien">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            <Input label="Quantité" required type="number" min="0" step="any" inputMode="decimal" value={form.quantite}
              onChange={(e) => maj({ quantite: e.target.value })} error={erreurQuantite || formErrors.quantite} />
            <Select label="Unité" value={form.unite} onChange={(e) => maj({ unite: e.target.value })}
              options={UNITES} placeholder="Aucune" />
            <Input label={`Prix (FCFA / ${unite})`} required type="number" min="0" step="any" inputMode="decimal" placeholder="0"
              className="col-span-2 sm:col-span-1" value={form.prix_unitaire} onChange={(e) => maj({ prix_unitaire: e.target.value })}
              error={erreurPrix || formErrors.prix_unitaire || formErrors.montant_total} />
          </div>
        </Etape>

        <Etape titre="3 · Où et quand">
          <div className="grid grid-cols-1 sm:grid-cols-[1fr_11rem] gap-3">
            <Select label="Campement" required value={form.campement_id || ''} options={optionsCampements}
              placeholder="Choisir un campement" onChange={(e) => maj({ campement_id: e.target.value })} error={formErrors.campement_id} />
            <Input label="Date" required type="date" max={today()} value={form.date}
              onChange={(e) => maj({ date: e.target.value })} error={formErrors.date} />
          </div>
        </Etape>

        <PlusDOptions resume="Justificatif, observation" ouvertParDefaut={Boolean(form.numero_justificatif || form.observation)}>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input label="N° de justificatif" placeholder="Facture, reçu…" value={form.numero_justificatif}
              onChange={(e) => maj({ numero_justificatif: e.target.value })} error={formErrors.numero_justificatif} />
            <Input label="Observation" value={form.observation}
              onChange={(e) => maj({ observation: e.target.value })} error={formErrors.observation} />
          </div>
        </PlusDOptions>
      </div>
    </Modal>
  );
}
