import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Eye, FileDown, Ban, RotateCcw, Wallet, CheckCircle2, Hourglass, ClipboardPen } from 'lucide-react';
import { Badge, Button, Card, KpiGrid } from '@/components/ui';
import { useApercuPdf } from '@/components/rapports/ApercuPdf';
import { paiementsCampementService } from '@/services';
import { useSuppression } from '@/hooks/useSuppression';
import { useToast } from '@/contexts/ToastContext';
import { showServerErrors } from '@/utils/errors';
import { formatDate, formatFCFA, formatNumber, formatPeriode } from '@/utils/format';

const TH = 'px-3 py-2.5 text-xs font-medium text-ink-500 whitespace-nowrap';
const TD = 'px-3 py-2.5 whitespace-nowrap';

/**
 * Compte d'un campement (refonte client) : ce qui lui est dû, ce qui lui a été payé et ce qui reste, mois par mois depuis
 * son premier mois d'activité ; tous ses paiements (reçu, annulation, réactivation) ; relevé PDF pour le responsable.
 * onChange : appelé après un paiement, une annulation ou une réactivation.
 */
export default function CompteCampement({ campementId, onChange }) {
  const toast = useToast();
  const { voir, dialogue: apercuRecu } = useApercuPdf();
  const [compte, setCompte] = useState(null);
  const [erreur, setErreur] = useState(false);

  const charger = useCallback(() => {
    paiementsCampementService.compte(campementId)
      .then((c) => { setCompte(c); setErreur(false); })
      .catch(() => setErreur(true));
  }, [campementId]);
  useEffect(() => { charger(); }, [charger]);
  const apres = () => { charger(); onChange?.(); };

  const { demander: demanderAnnulation, dialogue } = useSuppression({
    supprimer: (p) => paiementsCampementService.annuler(p.id),
    apres,
    titre: 'Annuler le paiement',
    libelleBouton: 'Annuler le paiement',
    message: (p) => `Annuler le paiement du ${formatDate(p.date)} (${formatFCFA(p.montant)}) ? Il reste dans l'historique ; `
      + 'le montant revient dans le reste à payer du campement.',
    succes: (p) => `Paiement du ${formatDate(p.date)} annulé`,
  });
  const reactiver = async (p) => {
    try { await paiementsCampementService.reactiver(p.id); toast.success(`Paiement du ${formatDate(p.date)} réactivé`); apres(); } catch (err) { showServerErrors(err, { toast }); }
  };

  if (erreur) return <Card className="p-5 text-sm text-earth-700">Impossible de charger le compte du campement.</Card>;
  if (!compte) return <Card className="p-5 text-sm text-ink-500">Calcul du compte du campement…</Card>;

  const { totaux, mois, paiements, campement } = compte;

  return (
    <section className="animate-fade-in space-y-4" aria-label="Compte du campement">
      <KpiGrid items={[
        { label: 'Travaux dus (depuis le début)', value: formatNumber(totaux.du), unit: 'FCFA', icon: Wallet, accent: 'forest' },
        { label: 'Payé au responsable', value: formatNumber(totaux.paye), unit: 'FCFA', icon: CheckCircle2, accent: 'leaf' },
        { label: 'Reste à payer', value: formatNumber(totaux.reste), unit: 'FCFA', icon: Hourglass, accent: 'earth' },
      ]} />

      <Card className="flex flex-wrap items-end gap-3 p-4">
        {/* Les documents à imprimer sont centralisés dans Rapports */}
        <Link to={`/rapport-mois?onglet=fiche&campement=${campement.id}`}
          className="btn ml-auto border border-ink-200 bg-white px-3 py-1.5 text-sm text-ink-700 hover:bg-ink-50">
          <ClipboardPen size={15} /> Fiche des travaux
        </Link>
        <Link to={`/rapport-mois?onglet=releve&campement=${campement.id}`}
          className="btn border border-ink-200 bg-white px-3 py-1.5 text-sm text-ink-700 hover:bg-ink-50">
          <FileDown size={15} /> Imprimer le relevé
        </Link>
      </Card>

      <Card className="overflow-hidden">
        <h3 className="px-4 pt-4 pb-2 text-sm font-semibold text-ink-800">Situation mois par mois</h3>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm" data-testid="compte-mois">
            <thead className="border-b border-ink-100 text-left">
              <tr>
                <th className={TH}>Mois</th><th className={`${TH} text-right`}>Reste des mois précédents</th>
                <th className={`${TH} text-right`}>Dû du mois</th><th className={`${TH} text-right`}>Payé</th>
                <th className={`${TH} text-right`}>Reste fin de mois</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100">
              {mois.map((m) => (
                <tr key={m.periode}>
                  <td className={`${TD} font-medium text-ink-800`}>{formatPeriode(m.periode)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{formatFCFA(m.reste_precedent)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{formatFCFA(m.du_mois)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{formatFCFA(m.paye_mois)}</td>
                  <td className={`${TD} text-right font-semibold tabular-nums text-ink-800`}>{formatFCFA(m.reste)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card className="p-4">
        <h3 className="mb-3 text-sm font-semibold text-ink-800">Paiements ({paiements.length})</h3>
        {!paiements.length ? <p className="text-sm text-ink-500">Aucun paiement pour ce campement.</p> : (
          <ul className="divide-y divide-ink-100" data-testid="compte-paiements">
            {paiements.map((p) => (
              <li key={p.id} className={`flex flex-wrap items-center gap-x-4 gap-y-2 py-2.5 ${p.annule ? 'text-ink-500' : ''}`}>
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-ink-800">
                    {formatDate(p.date)}
                    {p.annule && <Badge status="ANNULE" className="ml-2">Annulé</Badge>}
                  </p>
                  <p className="text-xs text-ink-500">{p.mode_libelle} · versé à {p.beneficiaire_nom}{p.reference ? ` · ${p.reference}` : ''}</p>
                </div>
                <span className={`font-semibold tabular-nums ${p.annule ? 'line-through' : 'text-ink-800'}`}>{formatFCFA(p.montant)}</span>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" onClick={() => voir(`Reçu du ${formatDate(p.date)}`, () => paiementsCampementService.voirRecu(p.id))}>
                    <Eye size={14} /> Aperçu
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => paiementsCampementService.telechargerRecu(p.id).catch((err) => showServerErrors(err, { toast }))}>
                    <FileDown size={14} /> Reçu
                  </Button>
                  {p.annule
                    ? <Button size="sm" variant="outline" onClick={() => reactiver(p)}><RotateCcw size={14} /> Réactiver</Button>
                    : <Button size="sm" variant="outline" onClick={() => demanderAnnulation(p)}><Ban size={14} /> Annuler</Button>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {dialogue}
      {apercuRecu}
    </section>
  );
}
