import { useState, useEffect } from 'react';
import { HardHat, Plus, Ban, RotateCcw, ClipboardPen } from 'lucide-react';
import { Link } from 'react-router-dom';
import PageHeader from '@/components/PageHeader';
import RowActions from '@/components/RowActions';
import TravailDetail from '@/components/TravailDetail';
import BlocPicker from '@/components/BlocPicker';
import SaisieActivite from '@/pages/travaux/SaisieActivite';
import { colonnesTravaux } from '@/pages/travaux/colonnes';
import { DataTable, Button, ErrorState, FiltrePeriode, Select } from '@/components/ui';
import { PERIODE_DU_MOIS, erreurPeriode, periodeActive, periodePourDate, plagePeriode } from '@/components/ui/FiltrePeriode';
import { compterFiltres } from '@/components/ui/Filtres';
import { useToast } from '@/contexts/ToastContext';
import { useSuppression } from '@/hooks/useSuppression';
import { useListeServeur } from '@/hooks/useListeServeur';
import { travauxService, blocsService, campementsService, activitesService } from '@/services';
import { formatFCFA } from '@/utils/format';
import { showServerErrors } from '@/utils/errors';
import { STATUT_TRAVAIL_LABELS } from '@/constants';

/**
 * Travaux = saisies d'activité (refonte client) : campement → blocs cochés → activité, unité (plants ou hectare),
 * quantité et prix saisi. Une saisie est payée à l'enregistrement (le Bilan mensuel n'en garde que le suivi). Plus d'équipe, de personnes ni de rémunération.
 */
export default function TravauxPage() {
  const toast = useToast();
  const [blocs, setBlocs] = useState([]);
  const [campements, setCampements] = useState([]);
  const [activites, setActivites] = useState([]);
  const [error, setError] = useState(false);
  const [filtreActivite, setFiltreActivite] = useState('');
  const [filtreStatut, setFiltreStatut] = useState('');
  const [filtreBloc, setFiltreBloc] = useState({ campement_id: '', bloc_id: '' });
  const [detail, setDetail] = useState(null);
  // Saisie : null fermée · 'nouvelle' · saisie modifiée
  const [saisie, setSaisie] = useState(null);

  // Liste paginée par le serveur : page, recherche, tri et filtres (activité, statut, campement / bloc)
  const [periode, setPeriode] = useState(PERIODE_DU_MOIS);
  const { lignes, serveur, chargement: loading, erreur, recharger } = useListeServeur({
    charger: (p) => travauxService.page(p),
    filtres: { type_travail_id: filtreActivite, statut: filtreStatut, campement_id: filtreBloc.campement_id, bloc_id: filtreBloc.bloc_id, ...plagePeriode(periode) },
    actif: !erreurPeriode(periode),
  });
  useEffect(() => { if (erreur) setError(true); }, [erreur]);

  useEffect(() => {
    Promise.all([blocsService.getAll(), campementsService.getAll(), activitesService.getAll()])
      .then(([b, c, a]) => { setBlocs(b); setCampements(c); setActivites(a); })
      .catch(() => setError(true));
  }, []);

  const remplacer = (travail) => {
    setDetail((courant) => (courant && courant.id === travail.id ? travail : courant));
    recharger();
  };

  const ouvrir = (travail = null) => {
    setDetail(null);
    setSaisie(travail || 'nouvelle');
  };

  const { demander: demanderSuppression, dialogue: dialogueSuppression } = useSuppression({
    supprimer: (row) => travauxService.remove(row.id),
    apres: () => { recharger(); setDetail(null); },
    titre: 'Supprimer la saisie',
    message: (row) => `Supprimer la saisie « ${row.activite} » du bloc « ${row.bloc_nom} » (${formatFCFA(row.montant_total)}) ? `
      + 'Cette action est irréversible ; pour garder une trace, annulez-la plutôt.',
    succes: (row) => `Saisie « ${row.activite} » supprimée`,
  });

  const { demander: demanderAnnulation, dialogue: dialogueAnnulation } = useSuppression({
    supprimer: async (row) => remplacer(await travauxService.annuler(row.id)),
    titre: 'Annuler la saisie',
    libelleBouton: 'Annuler la saisie',
    message: (row) => `Annuler « ${row.activite} » (${row.bloc_nom}, ${formatFCFA(row.montant_total)}) ? Elle ne compte plus dans le dû `
      + 'du campement ni dans les totaux ; elle reste consultable et « Rétablir » la remet en vigueur.',
    succes: (row) => `Saisie « ${row.activite} » annulée`,
  });

  const retablir = async (row) => {
    try {
      remplacer(await travauxService.retablir(row.id));
      toast.success(`Saisie « ${row.activite} » rétablie`);
    } catch (err) {
      showServerErrors(err, { toast });
    }
  };

  // « Modifier » visible ; annuler / rétablir et supprimer dans le menu « ⋯ »
  const ActionsCell = ({ row }) => (
    <RowActions
      onView={() => setDetail(row)}
      onEdit={row.statut !== 'ANNULE' ? () => ouvrir(row) : undefined}
      menu={[
        row.statut === 'ANNULE' && { label: 'Rétablir la saisie', icon: RotateCcw, onClick: () => retablir(row) },
        row.statut !== 'ANNULE' && { label: 'Annuler la saisie', icon: Ban, onClick: () => demanderAnnulation(row) },
      ]}
      onDelete={() => demanderSuppression(row)}
    />
  );

  const filtres = (
    <>
      <Select
        value={filtreActivite}
        onChange={(e) => setFiltreActivite(e.target.value)}
        options={activites.map((a) => ({ value: a.id, label: a.libelle }))}
        placeholder="Activité" emptyLabel="Toutes les activités"
        className="w-full sm:w-40"
      />
      <Select
        value={filtreStatut}
        onChange={(e) => setFiltreStatut(e.target.value)}
        options={Object.entries(STATUT_TRAVAIL_LABELS).map(([value, label]) => ({ value, label }))}
        placeholder="Statut" emptyLabel="Tous les statuts"
        className="w-full sm:w-40"
      />
      <FiltrePeriode value={periode} onChange={setPeriode} />
            <BlocPicker mode="filter" campements={campements} blocs={blocs} value={filtreBloc} onChange={setFiltreBloc} />
    </>
  );

  if (error) return <ErrorState onRetry={() => window.location.reload()} />;

  return (
    <div className="space-y-4 sm:space-y-5">
      <PageHeader
        title="Travaux"
        subtitle="Activités réalisées sur les blocs : quantité × prix unitaire"
        icon={HardHat}
        actions={(
          <>
            <Link to={`/rapport-mois?onglet=fiche${filtreBloc.campement_id ? `&campement=${filtreBloc.campement_id}` : ''}`}
              className="btn border border-ink-200 bg-white px-3 py-1.5 text-sm text-ink-700 hover:bg-ink-50">
              <ClipboardPen size={15} /> Fiche des travaux
            </Link>
            <Button size="sm" onClick={() => ouvrir()}><Plus size={16} /> Nouvelle saisie</Button>
          </>
        )}
      />
      <DataTable
        columns={colonnesTravaux}
        data={lignes}
        serveur={serveur}
        loading={loading}
        searchPlaceholder="Rechercher une saisie..."
        onRowClick={setDetail}
        actions={ActionsCell}
        filters={filtres}
        filtersActive={compterFiltres(filtreActivite, filtreStatut, filtreBloc.campement_id, filtreBloc.bloc_id) + (periodeActive(periode) ? 1 : 0)}
        onResetFilters={() => { setFiltreActivite(''); setFiltreStatut(''); setFiltreBloc({ campement_id: '', bloc_id: '' }); setPeriode(PERIODE_DU_MOIS); }}
        emptyTitle="Aucune saisie"
        emptyMessage="Saisissez une activité : choisissez le campement, cochez les blocs, puis la quantité et le prix."
        emptyAction={<Button size="sm" onClick={() => ouvrir()}><Plus size={14} /> Nouvelle saisie</Button>}
      />

      <TravailDetail travail={detail} onClose={() => setDetail(null)} onChange={remplacer}
        onAnnuler={(t) => demanderAnnulation(t)} onModifier={(t) => ouvrir(t)}
        onSupprimer={(t) => demanderSuppression(t)} />

      <SaisieActivite
        open={!!saisie} travail={saisie && saisie !== 'nouvelle' ? saisie : null} campements={campements} activites={activites}
        onClose={() => setSaisie(null)} onSaved={(date) => { setSaisie(null); setPeriode((p) => periodePourDate(date, p)); recharger(); activitesService.getAll().then(setActivites).catch(() => {}); }}
      />
      {dialogueSuppression}
      {dialogueAnnulation}
    </div>
  );
}
