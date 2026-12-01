import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Wallet, CheckCircle2, History, Hourglass, FileDown, Eye, Ban, RotateCcw } from 'lucide-react';
import { Button, Card, ChartCard, KpiGrid, BarresHorizontales } from '@/components/ui';
import { useApercuPdf } from '@/components/rapports/ApercuPdf';
import { paiementsCampementService } from '@/services';
import { useStyleGraphique } from '@/hooks/useStyleGraphique';
import { useSuppression } from '@/hooks/useSuppression';
import { useToast } from '@/contexts/ToastContext';
import { showServerErrors } from '@/utils/errors';
import { formatDate, formatFCFA, formatNumber, formatPeriode } from '@/utils/format';
import { nomUnite, parUnite } from '@/utils/unites';

const TH = 'px-3 py-2.5 text-xs font-medium text-ink-500 whitespace-nowrap';
const TD = 'px-3 py-2.5 whitespace-nowrap';

/**
 * État par campement du mois (refonte client, `SPEC_REFONTE.md` section 6) : quatre chiffres (dû, payé, reste des mois
 * précédents, reste), tableau bloc × activité (quantité × prix = total), graphiques par campement et paiements du mois.
 * campementId vide = tous les campements (sous-totaux et comparaison) ; le paiement se fait campement par campement.
 */
export default function EtatCampements({ periode, campementId }) {
  const style = useStyleGraphique();
  const toast = useToast();
  const { voir, dialogue: apercuRecu } = useApercuPdf();
  const [etat, setEtat] = useState(null);
  const [erreur, setErreur] = useState(false);

  const charger = useCallback(() => {
    if (!periode) return;
    paiementsCampementService.etat({ periode, campement_id: campementId || undefined })
      .then((r) => { setEtat(r); setErreur(false); })
      .catch(() => setErreur(true));
  }, [periode, campementId]);
  useEffect(() => { charger(); }, [charger]);

  const { demander: demanderAnnulation, dialogue } = useSuppression({
    supprimer: (p) => paiementsCampementService.annuler(p.id),
    apres: charger,
    titre: 'Annuler le paiement',
    libelleBouton: 'Annuler le paiement',
    message: (p) => `Annuler le paiement du ${formatDate(p.date)} (${formatFCFA(p.montant)}) ? Il reste dans l'historique, sa dépense disparaît `
      + 'et le montant revient dans le reste à payer du campement.',
    succes: (p) => `Paiement du ${formatDate(p.date)} annulé`,
  });
  const reactiver = async (p) => {
    try { await paiementsCampementService.reactiver(p.id); toast.success(`Paiement du ${formatDate(p.date)} réactivé`); charger(); } catch (err) { showServerErrors(err, { toast }); }
  };

  const campements = useMemo(() => etat?.campements || [], [etat]);
  const tous = !campementId;
  // Une couleur par activité, toujours la même dans la page (ordre d'apparition)
  const couleurs = useMemo(() => {
    const noms = [];
    campements.forEach((c) => c.lignes.forEach((l) => { if (!noms.includes(l.activite)) noms.push(l.activite); }));
    return Object.fromEntries(noms.map((n, i) => [n, style.activites[i % style.activites.length]]));
  }, [campements, style.activites]);
  const activites = Object.keys(couleurs);
  const series = activites.map((a, i) => ({ cle: `a${i}`, nom: a, couleur: couleurs[a] }));

  if (erreur) return <Card className="p-5 text-sm text-earth-700">Impossible de charger l&apos;état des campements.</Card>;
  if (!etat) return <Card className="p-5 text-sm text-ink-500">Calcul de l&apos;état des campements…</Card>;

  const t = etat.totaux;
  const seul = !tous ? campements[0] : null;
  const libelle = formatPeriode(etat.periode);
  const lignesTableau = campements.flatMap((c) => [
    ...c.lignes.map((l) => ({ type: 'ligne', campement: c, ...l })),
  ]);
  const nbLignes = campements.reduce((s, c) => s + c.lignes.length, 0);

  // Graphiques : par bloc (un campement) ou par campement (tous), montants répartis par activité
  const parBloc = seul ? Object.values(seul.lignes.reduce((acc, l) => {
    const cle = l.bloc_id;
    acc[cle] = acc[cle] || { name: l.bloc_nom };
    const k = `a${activites.indexOf(l.activite)}`;
    acc[cle][k] = (acc[cle][k] || 0) + l.montant;
    return acc;
  }, {})) : [];
  const parCampement = campements.map((c) => ({ name: c.nom, ...Object.fromEntries(activites.map((a, i) => [`a${i}`, c.lignes.filter((l) => l.activite === a).reduce((s, l) => s + l.montant, 0)])) }));
  const payeReste = campements.map((c) => ({ name: c.nom, paye: c.paye_mois, reste: Math.max(c.reste, 0) }));
  const paiements = campements.flatMap((c) => c.paiements.map((p) => ({ ...p, campement: c })))
    .sort((a, b) => (a.date < b.date ? 1 : -1));

  return (
    <section className="space-y-4" aria-labelledby="titre-etat-campements">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="titre-etat-campements" className="text-base font-semibold text-ink-800">
            État {seul ? `du ${seul.nom}` : 'des campements'} — {libelle}
          </h2>
          {seul?.responsable_nom && <p className="text-sm text-ink-500">Responsable : {seul.responsable_nom}{seul.responsable_telephone ? ` · ${seul.responsable_telephone}` : ''}</p>}
        </div>
        {seul ? (
          <div className="flex flex-wrap items-center gap-3">
            <Link to={`/campements/${seul.id}`} className="text-sm font-medium text-forest-700 hover:underline">Compte et relevé du campement</Link>
          </div>
        ) : null}
      </div>

      <KpiGrid items={[
        { label: 'Dû du mois', value: formatNumber(t.du_mois), unit: 'FCFA', icon: Wallet, accent: 'forest' },
        { label: 'Payé dans le mois', value: formatNumber(t.paye_mois), unit: 'FCFA', icon: CheckCircle2, accent: 'leaf' },
        { label: 'Reste des mois précédents', value: formatNumber(t.reste_precedent), unit: 'FCFA', icon: History, accent: 'olive' },
        { label: 'Reste à payer', value: formatNumber(t.reste), unit: 'FCFA', icon: Hourglass, accent: 'earth' },
      ]} />

      <Card className="overflow-hidden">
        <div className="flex items-center justify-between px-4 pt-4 pb-2">
          <h3 className="text-sm font-semibold text-ink-800">État des travaux</h3>
          <span className="text-xs text-ink-500">{nbLignes} ligne{nbLignes > 1 ? 's' : ''}</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[860px] text-sm" data-testid="etat-campements">
            <thead className="border-b border-ink-100 text-left">
              <tr>
                <th className={TH}>Bloc</th><th className={TH}>Campement</th><th className={`${TH} text-right`}>Superficie</th>
                <th className={`${TH} text-right`}>Plants</th><th className={TH}>Activité</th><th className={`${TH} text-right`}>Quantité</th>
                <th className={`${TH} text-right`}>Prix unitaire</th><th className={`${TH} text-right`}>Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100">
              {!nbLignes && <tr><td colSpan={8} className="px-3 py-6 text-center text-ink-500">Aucune saisie d&apos;activité ce mois-ci.</td></tr>}
              {lignesTableau.map((l) => (
                <tr key={`${l.campement.id}-${l.bloc_id}-${l.activite}-${l.unite}-${l.prix_unitaire.join('-')}`}>
                  <td className={`${TD} font-medium text-ink-800`}>{l.bloc_nom}</td>
                  <td className={TD}>{l.campement.nom}</td>
                  <td className={`${TD} text-right tabular-nums`}>{formatNumber(l.superficie)} ha</td>
                  <td className={`${TD} text-right tabular-nums`}>{formatNumber(l.nombre_plantes)}</td>
                  <td className={TD}><span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm align-[-1px]" style={{ background: couleurs[l.activite] }} />{l.activite}</td>
                  <td className={`${TD} text-right tabular-nums`}>{formatNumber(l.quantite)} <span className="text-xs text-ink-500">{nomUnite(l.unite)}</span></td>
                  <td className={`${TD} text-right tabular-nums`}>{l.prix_unitaire.map((p) => `${formatNumber(p)} F`).join(' et ')} <span className="text-xs text-ink-500">/ {parUnite(l.unite)}</span></td>
                  <td className={`${TD} text-right font-semibold tabular-nums text-ink-800`}>{formatFCFA(l.montant)}</td>
                </tr>
              ))}
            </tbody>
            {nbLignes > 0 && (
              <tfoot>
                <tr className="border-t border-forest-200 bg-forest-50 font-semibold">
                  <td className={TD} colSpan={7}>Total {tous ? 'de tous les campements' : 'du campement'}</td>
                  <td className={`${TD} text-right tabular-nums`}>{formatFCFA(t.du_mois)}</td>
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      </Card>

      {nbLignes > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {seul ? (
            <>
              <ChartCard title={`${seul.nom} · coût par bloc`} subtitle="Montant du mois de chaque bloc, réparti par activité">
                <BarresHorizontales data={parBloc} series={series} empile />
              </ChartCard>
              <ChartCard title={`${seul.nom} · coût par activité`} subtitle={`Part de chaque activité dans ${formatFCFA(seul.du_mois)}`}>
                <BarresHorizontales data={seul.par_activite.map((a) => ({ name: `${a.activite} · ${seul.du_mois ? Math.round((a.montant / seul.du_mois) * 100) : 0} %`, valeur: a.montant }))}
                  series={[{ cle: 'valeur', nom: 'Montant', couleur: style.ligne }]} />
              </ChartCard>
            </>
          ) : (
            <>
              <ChartCard title="Coût par campement" subtitle="Montant du mois de chaque campement, réparti par activité">
                <BarresHorizontales data={parCampement} series={series} empile />
              </ChartCard>
              <ChartCard title="Payé et reste par campement" subtitle="Payé dans le mois et reste à payer (mois précédents compris)">
                <BarresHorizontales data={payeReste} empile
                  series={[{ cle: 'paye', nom: 'Payé', couleur: style.paye }, { cle: 'reste', nom: 'Reste à payer', couleur: style.reste }]} />
              </ChartCard>
            </>
          )}
        </div>
      )}

      <Card className="p-4">
        <h3 className="mb-3 text-sm font-semibold text-ink-800">Paiements du mois</h3>
        {!paiements.length ? <p className="text-sm text-ink-500">Aucun paiement ce mois-ci.</p> : (
          <ul className="divide-y divide-ink-100">
            {paiements.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-ink-800">{formatDate(p.date)}{tous ? ` · ${p.campement.nom}` : ''}</p>
                  <p className="text-xs text-ink-500">{p.mode_libelle} · versé à {p.beneficiaire_nom}{p.reference ? ` · ${p.reference}` : ''}</p>
                </div>
                <span className="font-semibold tabular-nums text-ink-800">{formatFCFA(p.montant)}</span>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" onClick={() => voir(`Reçu du ${formatDate(p.date)}`, () => paiementsCampementService.voirRecu(p.id))}>
                    <Eye size={14} /> Aperçu
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => paiementsCampementService.telechargerRecu(p.id).catch((err) => showServerErrors(err, { toast }))}>
                    <FileDown size={14} /> Reçu
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => demanderAnnulation(p)}><Ban size={14} /> Annuler</Button>
                </div>
              </li>
            ))}
          </ul>
        )}
        <AnnulesDuMois campements={campements} periode={etat.periode} onReactiver={reactiver} />
      </Card>

      {dialogue}
      {apercuRecu}
    </section>
  );
}

// Paiements annulés du mois : ils restent visibles et peuvent être réactivés
function AnnulesDuMois({ campements, periode, onReactiver }) {
  const [annules, setAnnules] = useState([]);
  const ids = campements.map((c) => c.id).join(',');
  const cles = useMemo(() => campements.map((c) => `${c.id}:${c.paye_mois}:${c.paiements.length}`).join('|'), [campements]);
  useEffect(() => {
    if (!ids) { setAnnules([]); return; }
    paiementsCampementService.getAll()
      .then((liste) => setAnnules(liste.filter((p) => p.annule && p.periode === periode && ids.split(',').includes(String(p.campement_id)))))
      .catch(() => setAnnules([]));
  }, [ids, cles, periode]);
  if (!annules.length) return null;
  return (
    <div className="mt-3 border-t border-ink-100 pt-3">
      <p className="mb-1 text-xs font-medium text-ink-500">Paiements annulés ce mois-ci</p>
      <ul className="space-y-1">
        {annules.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center gap-3 text-sm text-ink-500">
            <span className="line-through tabular-nums">{formatDate(p.date)} · {formatFCFA(p.montant)}</span>
            <Button size="sm" variant="outline" onClick={() => onReactiver(p)}><RotateCcw size={14} /> Réactiver</Button>
          </li>
        ))}
      </ul>
    </div>
  );
}
