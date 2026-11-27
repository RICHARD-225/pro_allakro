import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { TreePine, Plus, MapPin, Leaf, Wallet, Hourglass, CheckCircle2, Receipt, Phone } from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import CampementModal from '@/components/exploitation/CampementModal';
import VignetteCampement from '@/components/VignetteCampement';
import RowActions from '@/components/RowActions';
import { DataTable, Badge, Button, ErrorState, KpiGrid } from '@/components/ui';
import { useSuppression } from '@/hooks/useSuppression';
import { apercuCampementsService, campementsService, plantationsService } from '@/services';
import { formatFCFA, formatNumber, formatPeriode } from '@/utils/format';

const somme = (lignes, cle) => lignes.reduce((t, c) => t + Number(c[cle] || 0), 0);

/**
 * Campements (21 nov. 2026) : la liste montre, pour chaque campement, l'essentiel (responsable, blocs, superficie, plants)
 * et sa situation du mois (travaux, dépenses, payé, reste à payer). Un clic ouvre la fiche : statistiques, travaux et
 * résumé des mois passés.
 */
export default function CampementsPage() {
  const navigate = useNavigate();
  const [data, setData] = useState([]);
  const [periode, setPeriode] = useState('');
  const [plantations, setPlantations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [edition, setEdition] = useState(null);

  const charger = useCallback(() => apercuCampementsService.liste()
    .then((r) => { setData(r.campements); setPeriode(r.periode); })
    .catch(() => setError(true))
    .finally(() => setLoading(false)), []);

  useEffect(() => {
    charger();
    plantationsService.getAll().then(setPlantations).catch(() => setPlantations([]));
  }, [charger]);

  const { demander, dialogue } = useSuppression({
    supprimer: (row) => campementsService.remove(row.id),
    apres: () => charger(),
    message: (row) => `Supprimer le campement « ${row.nom} » ? Un campement qui a des blocs ou des opérations ne peut pas être supprimé : désactivez-le plutôt.`,
    succes: (row) => `Campement ${row.nom} supprimé`,
  });

  const ouvrir = (campement = null) => setEdition(campement || 'nouveau');
  const mois = periode ? formatPeriode(periode) : 'ce mois';

  const columns = [
    { key: 'nom', header: 'Campement', sortable: true, render: (row) => (
      <div className="flex items-center gap-3">
        <VignetteCampement campement={row} />
        <span className="min-w-0">
          <span className="block font-semibold text-ink-800">
            {row.nom}{!row.actif && <Badge status="inactive" className="ml-2">Inactif</Badge>}
          </span>
          <span className="block text-xs font-normal text-ink-500">{row.plantation_nom}</span>
          {row.localisation && (
            <span className="mt-0.5 flex items-center gap-1 text-xs font-normal text-ink-500"><MapPin size={12} className="shrink-0" />{row.localisation}</span>
          )}
        </span>
      </div>
    ) },
    { key: 'responsable_nom', header: 'Responsable', render: (row) => (row.responsable_nom ? (
      <span className="block">
        <span className="block text-ink-800">{row.responsable_nom}</span>
        {row.responsable_telephone && <span className="flex items-center gap-1 text-xs tabular-nums text-ink-500"><Phone size={11} />{row.responsable_telephone}</span>}
      </span>
    ) : <span className="text-ink-400">Non renseigné</span>) },
    { key: 'superficie', header: 'Terrain', sortable: true, mobile: false, render: (row) => (
      <span className="block tabular-nums">
        <span className="block text-ink-800">{row.nb_blocs} bloc{row.nb_blocs > 1 ? 's' : ''} · {formatNumber(row.superficie)} ha</span>
        <span className="block text-xs text-ink-500">{formatNumber(row.nombre_plantes)} plants</span>
      </span>
    ) },
    { key: 'du_mois', header: `Travaux · ${mois}`, sortable: true, render: (row) => (
      <span className="block tabular-nums">
        <span className="block font-medium text-ink-800">{formatFCFA(row.du_mois)}</span>
        <span className="block text-xs text-ink-500">{row.nb_travaux_mois} saisie{row.nb_travaux_mois > 1 ? 's' : ''}</span>
      </span>
    ) },
    { key: 'depenses_mois', header: 'Dépenses du mois', sortable: true, mobile: false, render: (row) => <span className="tabular-nums">{formatFCFA(row.depenses_mois)}</span> },
    { key: 'reste', header: 'Reste à payer', sortable: true, render: (row) => (row.reste > 0
      ? <span className="font-semibold tabular-nums text-earth-700">{formatFCFA(row.reste)}</span>
      : <Badge status="PAYEE">Soldé</Badge>) },
  ];

  const ActionsCell = ({ row }) => (
    <RowActions onView={() => navigate(`/campements/${row.id}`)} onEdit={() => ouvrir(row)} onDelete={() => demander(row)} />
  );

  if (error) return <ErrorState onRetry={() => window.location.reload()} />;

  return (
    <div className="space-y-4 sm:space-y-5">
      <PageHeader
        title="Campements"
        subtitle={`${data.length} campement${data.length > 1 ? 's' : ''} · ${somme(data, 'nb_blocs')} blocs · ${mois}`}
        icon={TreePine}
        actions={<Button size="sm" onClick={() => ouvrir()}><Plus size={16} /> Nouveau campement</Button>}
      />
      <KpiGrid items={[
        { label: 'Superficie', value: formatNumber(somme(data, 'superficie')), unit: 'ha', icon: Leaf, accent: 'leaf' },
        { label: 'Travaux du mois', value: formatNumber(somme(data, 'du_mois')), unit: 'FCFA', icon: Wallet, accent: 'sage' },
        { label: 'Dépenses du mois', value: formatNumber(somme(data, 'depenses_mois')), unit: 'FCFA', icon: Receipt, accent: 'olive' },
        { label: 'Payé dans le mois', value: formatNumber(somme(data, 'paye_mois')), unit: 'FCFA', icon: CheckCircle2, accent: 'leaf' },
        { label: 'Reste à payer', value: formatNumber(somme(data, 'reste')), unit: 'FCFA', icon: Hourglass, accent: 'earth' },
      ]} />
      <DataTable
        columns={columns}
        data={data}
        loading={loading}
        searchPlaceholder="Rechercher un campement..."
        searchKeys={['nom', 'plantation_nom', 'responsable_nom']}
        onRowClick={(row) => navigate(`/campements/${row.id}`)}
        actions={ActionsCell}
        emptyAction={<Button size="sm" onClick={() => ouvrir()}><Plus size={14} /> Nouveau campement</Button>}
      />
      {dialogue}

      <CampementModal
        open={!!edition}
        onClose={() => setEdition(null)}
        campement={edition && edition !== 'nouveau' ? edition : null}
        plantations={plantations}
        onEnregistre={() => charger()}
      />
    </div>
  );
}
