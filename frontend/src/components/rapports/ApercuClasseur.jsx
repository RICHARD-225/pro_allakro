import { useEffect, useState } from 'react';
import { Download, Loader2 } from 'lucide-react';
import { Button, Modal } from '@/components/ui';
import { rapportsService } from '@/services';
import { useToast } from '@/contexts/ToastContext';
import { showServerErrors } from '@/utils/errors';

const SYNTHESE = 'Synthèse';
const ALIGNEMENT = { droite: 'text-right tabular-nums', centre: 'text-center', gauche: 'text-left' };

function Tableau({ tableau }) {
  const { colonnes, lignes, total, masquees, nb_lignes: nb } = tableau;
  return (
    <section className="space-y-1.5">
      {tableau.titre && <h4 className="text-sm font-semibold text-ink-800">{tableau.titre}</h4>}
      {!nb ? (
        <p className="rounded-lg bg-cream-50 px-3 py-4 text-center text-sm text-ink-500">{tableau.vide}</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-ink-200/80">
          <table className="w-full min-w-max border-collapse text-xs">
            <thead>
              <tr className="bg-forest-900 text-white">
                {colonnes.map((c, i) => <th key={`${c.titre}-${i}`} className={`px-3 py-2 font-semibold ${ALIGNEMENT[c.alignement]}`}>{c.titre}</th>)}
              </tr>
            </thead>
            <tbody>
              {lignes.map((ligne, i) => (
                <tr key={i} className={`border-t border-ink-100 ${i % 2 ? 'bg-cream-50/60' : 'bg-white'}`}>
                  {ligne.map((v, j) => <td key={j} className={`px-3 py-1.5 text-ink-800 ${ALIGNEMENT[colonnes[j].alignement]}`}>{v}</td>)}
                </tr>
              ))}
              {total && (
                <tr className="border-t-2 border-forest-200 bg-forest-50 font-semibold">
                  {total.map((v, j) => <td key={j} className={`px-3 py-1.5 text-forest-900 ${ALIGNEMENT[colonnes[j].alignement]}`}>{v}</td>)}
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {masquees > 0 && <p className="text-xs text-ink-500">… et {masquees} ligne{masquees > 1 ? 's' : ''} de plus, dans le fichier.</p>}
      {tableau.note && <p className="text-xs text-ink-500">{tableau.note}</p>}
    </section>
  );
}

function Synthese({ indicateurs }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {indicateurs.map((groupe) => (
        <section key={groupe.theme} className="rounded-xl border border-ink-200/80 p-4">
          <h4 className="text-xs font-semibold text-forest-700">{groupe.theme}</h4>
          <dl className="mt-2 space-y-1.5">
            {groupe.valeurs.map((v) => (
              <div key={v.libelle} className="flex items-baseline justify-between gap-3 text-sm">
                <dt className="text-ink-600">{v.libelle}</dt>
                <dd className="font-semibold tabular-nums text-ink-900">{v.valeur}</dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </div>
  );
}

/**
 * Aperçu du classeur Excel : une pastille par feuille, et pour chacune ses premiers tableaux tels qu'ils seront dans le
 * fichier. Rien n'est téléchargé tant qu'on ne le demande pas.
 */
export default function ApercuClasseur({ open, onClose, params, onTelecharger, telechargement }) {
  const toast = useToast();
  const [donnees, setDonnees] = useState(null);
  const [feuille, setFeuille] = useState(SYNTHESE);

  useEffect(() => {
    if (!open) return undefined;
    let annule = false;
    setDonnees(null); setFeuille(SYNTHESE);
    rapportsService.apercu(params)
      .then((d) => { if (!annule) setDonnees(d); })
      .catch((err) => { if (!annule) { onClose(); showServerErrors(err, { toast }); } });
    return () => { annule = true; };
  }, [open, params.periode, params.campement_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const courante = donnees?.feuilles.find((f) => f.nom === feuille);
  const onglets = donnees ? [{ nom: SYNTHESE }, ...donnees.feuilles] : [];

  return (
    <Modal
      open={open}
      onClose={onClose}
      size="xl"
      title="Aperçu du classeur Excel"
      footer={(
        <>
          {donnees && <span className="mr-auto hidden text-xs text-ink-500 sm:block">{donnees.periode} · {donnees.perimetre}</span>}
          <Button variant="outline" onClick={onClose}>Fermer</Button>
          <Button onClick={onTelecharger} loading={telechargement}>{!telechargement && <Download size={16} />} Télécharger le classeur</Button>
        </>
      )}
    >
      {!donnees ? (
        <div className="flex h-60 flex-col items-center justify-center gap-3 text-sm text-ink-500" role="status">
          <Loader2 size={22} className="animate-spin text-forest-600" /> Préparation de l'aperçu…
        </div>
      ) : (
        <div className="space-y-4" data-testid="apercu-classeur">
          <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1 scrollbar-none" role="tablist" aria-label="Feuilles du classeur">
            {onglets.map((o) => (
              <button key={o.nom} type="button" role="tab" aria-selected={o.nom === feuille} onClick={() => setFeuille(o.nom)}
                className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-medium transition-colors ${o.nom === feuille
                  ? 'bg-forest-700 text-white' : 'bg-cream-100 text-ink-600 hover:bg-forest-50 hover:text-forest-800'}`}>
                {o.nom}
              </button>
            ))}
          </div>
          {feuille === SYNTHESE ? (
            <>
              <p className="text-sm text-ink-500">Les indicateurs clés du mois, avec des graphiques et le sommaire des {donnees.feuilles.length} autres feuilles.</p>
              <Synthese indicateurs={donnees.indicateurs} />
            </>
          ) : (
            <>
              <div>
                <h3 className="text-base font-semibold text-ink-900">{courante.titre}</h3>
                <p className="text-sm text-ink-500">{courante.description}</p>
              </div>
              <div className="space-y-5">{courante.tableaux.map((t, i) => <Tableau key={`${t.titre}-${i}`} tableau={t} />)}</div>
            </>
          )}
        </div>
      )}
    </Modal>
  );
}
