import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Leaf, Plus } from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import BlocModal from '@/components/exploitation/BlocModal';
import RowActions from '@/components/RowActions';
import { DataTable, Badge, Button, ErrorState, Select } from '@/components/ui';
import { compterFiltres } from '@/components/ui/Filtres';
import { useSuppression } from '@/hooks/useSuppression';
import { ActivitesDuMois, DerniereSaisie, SITUATION_VIDE, Terrain, TravauxDuMois } from '@/components/exploitation/SituationBloc';
import { apercuBlocsService, blocsService, campementsService } from '@/services';

export default function BlocsPage() {
  const navigate = useNavigate();
  const [data, setData] = useState([]);
  const [campements, setCampements] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [filterCampement, setFilterCampement] = useState('');
  const [edition, setEdition] = useState(null);

  const { demander, dialogue } = useSuppression({
    supprimer: (row) => blocsService.remove(row.id),
    apres: (row) => setData((d) => d.filter((x) => x.id !== row.id)),
    message: (row) => `Supprimer le bloc « ${row.nom} » (${row.campement_nom}) ? Un bloc qui a des travaux ou des dépenses ne peut pas être supprimé : désactivez-le plutôt.`,
    succes: (row) => `Bloc « ${row.nom} » supprimé`,
  });

  useEffect(() => {
    Promise.all([blocsService.getAll(), campementsService.getAll(), apercuBlocsService.liste()])
      .then(([blocs, camps, situations]) => {
        const parBloc = Object.fromEntries(situations.blocs.map((s) => [s.id, s]));
        setData(blocs.map((b) => ({ ...SITUATION_VIDE, ...parBloc[b.id], ...b })));
        setCampements(camps);
      })
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, []);

  const filtered = data.filter((b) => !filterCampement || b.campement_id === filterCampement);

  const ouvrir = (bloc = null) => setEdition(bloc || 'nouveau');

  const columns = [
    { key: 'nom', header: 'Bloc', sortable: true, render: (row) => (
      <span>
        <span className="font-medium text-ink-800">{row.nom}</span>
        <span className="block text-xs font-normal text-ink-500">{row.campement_nom}{row.localisation ? ` · ${row.localisation}` : ''}</span>
      </span>
    ) },
    { key: 'superficie', header: 'Terrain', sortable: true, render: (row) => <Terrain row={row} /> },
    { key: 'travaux_mois', header: 'Travaux du mois', sortable: true, render: (row) => <TravauxDuMois row={row} /> },
    { key: 'activites_mois', header: 'Activités du mois', mobile: false, render: (row) => <ActivitesDuMois row={row} /> },
    { key: 'derniere_saisie', header: 'Dernière saisie', sortable: true, mobile: false, render: (row) => <DerniereSaisie row={row} /> },
    { key: 'actif', header: 'Statut', mobile: false, render: (row) => <Badge status={row.actif ? 'active' : 'inactive'}>{row.actif ? 'Actif' : 'Inactif'}</Badge> },
  ];

  const ActionsCell = ({ row }) => (
    <RowActions onView={() => navigate(`/blocs/${row.id}`)} onEdit={() => ouvrir(row)}
      onDelete={() => demander(row)} />
  );

  if (error) return <ErrorState onRetry={() => window.location.reload()} />;

  return (
    <div className="space-y-4 sm:space-y-5">
      <PageHeader
        title="Blocs / Parcelles"
        subtitle="Le terrain et les travaux du mois de chaque bloc"
        icon={Leaf}
        actions={<Button size="sm" onClick={() => ouvrir()}><Plus size={16} /> Nouveau bloc</Button>}
      />
      <DataTable
        columns={columns}
        data={filtered}
        loading={loading}
        searchPlaceholder="Rechercher un bloc..."
        searchKeys={['nom', 'campement_nom']}
        onRowClick={(row) => navigate(`/blocs/${row.id}`)}
        actions={ActionsCell}
        filters={(
          <Select
            value={filterCampement}
            onChange={(e) => setFilterCampement(e.target.value)}
            options={campements.map((c) => ({ value: c.id, label: c.nom }))}
            placeholder="Campement" emptyLabel="Tous les campements"
            className="w-full sm:w-40"
          />
        )}
        filtersActive={compterFiltres(filterCampement)}
        onResetFilters={() => setFilterCampement('')}
        emptyTitle="Aucun bloc"
        emptyAction={<Button size="sm" onClick={() => ouvrir()}><Plus size={14} /> Nouveau bloc</Button>}
      />
      {dialogue}

      <BlocModal
        open={!!edition}
        onClose={() => setEdition(null)}
        bloc={edition && edition !== 'nouveau' ? edition : null}
        campements={campements}
        onEnregistre={(item, modification) => setData((d) => (modification ? d.map((x) => (x.id === item.id ? { ...x, ...item } : x)) : [{ ...SITUATION_VIDE, ...item }, ...d]))}
      />
    </div>
  );
}
