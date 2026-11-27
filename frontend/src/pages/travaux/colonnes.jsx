import { Badge } from '@/components/ui';
import { formatFCFA, formatDate, formatPrix, formatQuantite } from '@/utils/format';
import { STATUT_DEPENSE_LABELS, STATUT_TRAVAIL_LABELS } from '@/constants';


// Colonnes du tableau des travaux (saisies d'activité) : le paiement se fait par campement, dans le Bilan mensuel
export const colonnesTravaux = [
  {
    key: 'activite', header: 'Activité', sortable: true,
    render: (row) => (
      <span className="block min-w-0">
        <span className="font-medium text-ink-800">{row.activite}</span>
        {row.precision_requise && <span className="ml-1.5 text-2xs font-normal text-ink-500">(autre)</span>}
        {/* Sur téléphone, le bloc et la date sous l'activité (les colonnes dédiées sont masquées) */}
        <span className="block text-xs font-normal text-ink-500 md:hidden">
          {row.bloc_nom} · {row.campement_nom} · {formatDate(row.date_travail)}
        </span>
      </span>
    ),
  },
  {
    key: 'bloc_nom', header: 'Bloc', sortable: true, mobile: false,
    render: (row) => (
      <span>
        <span className="text-xs font-medium">{row.bloc_nom}</span>
        <span className="block text-xs text-ink-500">{row.campement_nom}</span>
      </span>
    ),
  },
  {
    key: 'date_travail', header: 'Date', sortable: true, mobile: false,
    render: (row) => <span className="tabular-nums">{formatDate(row.date_travail)}</span>,
  },
  {
    key: 'quantite', header: 'Quantité × prix', sortable: true, mobile: false,
    render: (row) => (
      <span className="tabular-nums">
        {formatQuantite(row.quantite, row.unite)}
        <span className="block text-xs text-ink-500">× {formatPrix(row.prix_unitaire, row.unite)}</span>
      </span>
    ),
  },
  {
    key: 'montant_total', header: 'Montant', sortable: true,
    render: (row) => <span className="tabular-nums font-medium">{formatFCFA(row.montant_total)}</span>,
  },
  {
    key: 'statut', header: 'Statut',
    // Saisie valide : son paiement (Payée ; À payer ou Payée en partie pour d'anciennes saisies) ; annulée : « Annulé »
    render: (row) => (row.statut !== 'ANNULE' && row.paiement_statut
      ? <Badge status={row.paiement_statut}>{STATUT_DEPENSE_LABELS[row.paiement_statut] || row.paiement_statut_libelle}</Badge>
      : <Badge status={row.statut}>{STATUT_TRAVAIL_LABELS[row.statut] || row.statut}</Badge>),
  },
];
