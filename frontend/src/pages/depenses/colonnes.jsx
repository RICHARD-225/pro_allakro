import { Badge } from '@/components/ui';
import { formatDate, formatFCFA, formatPeriode, formatPrix, formatQuantite } from '@/utils/format';
import { STATUT_DEPENSE_LABELS } from '@/constants';

const formatNombreUnite = (row) => `${formatQuantite(row.quantite, row.unite)} × ${formatPrix(row.prix_unitaire, row.unite)}`;

// Page d'origine d'une dépense automatique : saisie d'activité (Travaux), achat, ancien paiement de campement
export const pageSource = (row) => ({ TRAVAIL: '/travaux', CAMPEMENT: '/bilan' }[row.origine?.type] || '/particuliers');

// Libellé court : pour un paiement de campement, sa nature et le responsable payé plutôt que la longue désignation
// générée
function Designation({ row }) {
  const o = row.origine;
  if (o?.type === 'CAMPEMENT') {
    return (
      <span className="block max-w-[18rem] whitespace-normal">
        <span className="font-medium text-ink-800">Paiement du campement</span>
        {o.beneficiaire_nom && <span className="block text-xs text-ink-500">{o.beneficiaire_nom}</span>}
      </span>
    );
  }
  return (
    <span className="block max-w-[18rem] whitespace-normal">
      <span className="font-medium text-ink-800">{row.designation}</span>
      {o?.type === 'ACHAT' && <span className="block text-xs text-ink-500">Achat à un particulier</span>}
      {o?.type === 'TRAVAIL' && <span className="block text-xs text-ink-500">Saisie d&apos;activité · {formatNombreUnite(row)}</span>}
      {!o && row.rubrique === 'PREVISIONS' && <span className="block text-xs font-medium text-olive-700">Prévision</span>}
    </span>
  );
}

// Colonnes du tableau des dépenses (clés de tri : voir `ordering_fields` de DepenseViewSet)
export const colonnesDepenses = [
  { key: 'designation', header: 'Désignation', sortable: true, render: (row) => <Designation row={row} /> },
  { key: 'categorie', header: 'Catégorie / période', sortable: true, render: (row) => (
    <span>
      <span className="text-ink-700">{row.categorie}</span>
      <span className="block text-xs text-ink-500">{formatPeriode(row.periode)}</span>
    </span>
  ) },
  { key: 'campement_nom', header: 'Campement', mobile: false, render: (row) => (
    <span className={row.campement_id ? 'text-ink-700' : 'text-ink-500 italic'}>{row.campement_nom}</span>
  ) },
  { key: 'date', header: 'Date', sortable: true, mobile: false, render: (row) => <span className="tabular-nums">{formatDate(row.date)}</span> },
  { key: 'montant_total', header: 'Montant', sortable: true, render: (row) => <span className="tabular-nums font-medium">{formatFCFA(row.montant_total)}</span> },
  { key: 'statut', header: 'Statut', mobile: false, render: (row) => <Badge status={row.statut}>{STATUT_DEPENSE_LABELS[row.statut]}</Badge> },
];
