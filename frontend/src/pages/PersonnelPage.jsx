import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Users, Plus, Phone, TreePine, UserCheck, UserX } from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import NouveauResponsableModal from '@/components/NouveauResponsableModal';
import RowActions from '@/components/RowActions';
import { DataTable, Badge, Button, ErrorState, KpiGrid, Select } from '@/components/ui';
import { compterFiltres } from '@/components/ui/Filtres';
import { useSuppression } from '@/hooks/useSuppression';
import { campementsService, personnesService } from '@/services';

const initiales = (nom) => nom.split(' ').map((m) => m[0]).slice(0, 2).join('').toUpperCase();

/**
 * Personnel (21 nov. 2026) : les personnes de l'exploitation, c'est-à-dire les responsables de campement (ceux qui reçoivent
 * les paiements) et le compte de connexion. Ajout, modification et suppression se font ici ; l'affectation à un
 * campement se choisit dans le campement.
 */
export default function PersonnelPage() {
  const [data, setData] = useState([]);
  const [campements, setCampements] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [edition, setEdition] = useState(null); // null : fermé · 'nouveau' · personne modifiée
  const [filtreStatut, setFiltreStatut] = useState('');

  const charger = () => Promise.all([personnesService.getAll(), campementsService.getAll()])
    .then(([p, c]) => { setData(p); setCampements(c); })
    .catch(() => setError(true))
    .finally(() => setLoading(false));
  useEffect(() => { charger(); }, []);

  const { demander, dialogue } = useSuppression({
    supprimer: (row) => personnesService.remove(row.id),
    apres: (row) => setData((d) => d.filter((x) => x.id !== row.id)),
    message: (row) => `Supprimer ${row.nom_complet} ? Une personne responsable d'un campement ou liée à un compte ne peut pas être supprimée : désactivez-la plutôt.`,
    succes: (row) => `${row.nom_complet} supprimé(e)`,
  });

  const idCampement = (nom) => campements.find((c) => c.nom === nom)?.id;
  const personnes = data.filter((p) => (filtreStatut === 'actif' ? p.actif : filtreStatut === 'inactif' ? !p.actif : true));
  const responsables = data.filter((p) => p.campements?.length);

  const columns = [
    { key: 'nom_complet', header: 'Personne', sortable: true, render: (row) => (
      <div className="flex items-center gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-forest-50 text-xs font-semibold text-forest-700">{initiales(row.nom_complet)}</span>
        <span className="min-w-0">
          <span className="block font-semibold text-ink-800">{row.nom_complet}</span>
          {row.telephone && <span className="flex items-center gap-1 text-xs tabular-nums text-ink-500"><Phone size={12} />{row.telephone}</span>}
        </span>
      </div>
    ) },
    { key: 'campements', header: 'Rôle', render: (row) => (
      <span className="flex flex-wrap items-center gap-1.5">
        {row.compte && <Badge status="active">{row.compte}</Badge>}
        {(row.campements || []).map((nom) => (
          <Link key={nom} to={idCampement(nom) ? `/campements/${idCampement(nom)}` : '/campements'} onClick={(e) => e.stopPropagation()}
            className="inline-flex items-center gap-1 rounded-full bg-cream-100 px-2 py-0.5 text-xs text-ink-700 hover:bg-forest-50 hover:text-forest-700">
            <TreePine size={11} />Responsable · {nom}
          </Link>
        ))}
        {!row.compte && !(row.campements || []).length && <span className="text-ink-400">Sans campement</span>}
      </span>
    ) },
    { key: 'actif', header: 'Statut', mobile: false, render: (row) => <Badge status={row.actif ? 'active' : 'inactive'}>{row.actif ? 'Actif' : 'Inactif'}</Badge> },
  ];

  const Actions = ({ row }) => <RowActions onEdit={() => setEdition(row)} onDelete={() => demander(row)} />;

  if (error) return <ErrorState onRetry={() => window.location.reload()} />;

  return (
    <div className="space-y-4 sm:space-y-5">
      <PageHeader
        title="Personnel"
        subtitle="Responsables de campement et compte de connexion"
        icon={Users}
        actions={<Button size="sm" onClick={() => setEdition('nouveau')}><Plus size={16} /> Nouvelle personne</Button>}
      />
      <KpiGrid items={[
        { label: 'Personnes', value: data.length, icon: Users, accent: 'forest' },
        { label: 'Responsables de campement', value: responsables.length, icon: UserCheck, accent: 'leaf' },
        { label: 'Sans campement', value: data.filter((p) => !p.compte && !p.campements?.length).length, icon: UserX, accent: 'earth' },
      ]} />
      <DataTable
        columns={columns}
        data={personnes}
        loading={loading}
        searchPlaceholder="Rechercher une personne..."
        searchKeys={['nom_complet', 'telephone']}
        onRowClick={(row) => setEdition(row)}
        actions={Actions}
        filters={(
          <Select value={filtreStatut} onChange={(e) => setFiltreStatut(e.target.value)}
            options={[{ value: 'actif', label: 'Actifs' }, { value: 'inactif', label: 'Inactifs' }]}
            placeholder="Statut" emptyLabel="Tous les statuts" className="w-full sm:w-40" />
        )}
        filtersActive={compterFiltres(filtreStatut)}
        onResetFilters={() => setFiltreStatut('')}
        emptyTitle="Aucune personne"
        emptyAction={<Button size="sm" onClick={() => setEdition('nouveau')}><Plus size={14} /> Nouvelle personne</Button>}
      />
      {dialogue}

      <NouveauResponsableModal
        open={!!edition}
        personne={edition && edition !== 'nouveau' ? edition : null}
        onClose={() => setEdition(null)}
        onCree={() => charger()}
      />
    </div>
  );
}
