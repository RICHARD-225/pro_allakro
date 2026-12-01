import { Fragment } from 'react';
import { Card } from '@/components/ui';
import { formatDate, formatFCFA, formatNumber } from '@/utils/format';

// Une couleur par rubrique : vert pour Dépenses plantation (travaux, salaires, achats…), ambre pour Prévisions. `fort` : le nom
// de la rubrique et son total ; `douces` : deux teintes qui alternent d'une catégorie à l'autre.
const COULEURS = {
  PLANTATION: { fort: 'bg-forest-100', douces: ['bg-forest-50', 'bg-forest-50/40'], texte: 'text-forest-900' },
  PREVISIONS: { fort: 'bg-amber-100/80', douces: ['bg-amber-50', 'bg-amber-50/50'], texte: 'text-amber-900' },
};
const coutUnitaire = (l) => (l.cout_unitaire == null ? '' : `${formatNumber(l.cout_unitaire)}${l.cout_moyen ? ' (moy.)' : ''}`);
const nombre = (l) => (l.nombre == null ? '' : formatNumber(l.nombre));
const montant = (v) => formatNumber(Math.round(v));
const nbLignes = (groupes) => groupes.reduce((t, g) => t + g.lignes.length, 0);
const ENTETES = ['Rubriques', 'Désignations', 'Coûts unitaires', 'Nombres', '', 'Coûts totaux', 'Coût / rubrique', 'Cumul'];

/**
 * Aperçu du rapport du mois, tel qu'il sera imprimé (feuille du client) : une rubrique par bloc (Dépenses plantation :
 * travaux, salaires, achats… ; Prévisions : carburant, loyer…), les catégories en bandes de couleur, « Coût / rubrique »
 * (un total pour Dépenses plantation, un par catégorie dans Prévisions) et un seul « Cumul » pour tout le tableau. Suivent le pied « Fait à … » puis les annexes. Affiché à la
 * demande : la page sert d'abord à imprimer.
 */
export default function ApercuRapportMois({ donnees, lieu, signataire, dateSignature }) {
  const total = nbLignes(donnees.rubriques.flatMap((r) => r.groupes));
  let ligneGlobale = 0;
  return (
    <Card className="overflow-hidden">
      <div className="border-b border-ink-200/70 px-5 py-5 text-center sm:px-8">
        <p className="text-xs font-medium text-forest-700">ALLAKRO · Gestion des plantations</p>
        <h2 className="mt-1 text-xl font-semibold tracking-tight text-ink-900 sm:text-2xl">Rapport du mois de {donnees.mois_annee}</h2>
        <p className="mt-1 text-sm text-ink-500">{donnees.perimetre} · montants en FCFA</p>
      </div>

      {!donnees.rubriques.length ? (
        <p className="px-6 py-10 text-center text-sm text-ink-500">Aucune dépense ce mois-ci.</p>
      ) : (
        <>
          <div className="hidden overflow-x-auto lg:block">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="bg-forest-900 text-white">
                  {ENTETES.map((t, i) => (
                    <th key={`${t}-${i}`} className={`px-3 py-2.5 text-xs font-semibold ${i >= 2 && i <= 5 ? 'text-right' : ''} ${i === 0 || i >= 6 ? 'text-center' : 'text-left'}`}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {donnees.rubriques.map((r) => {
                  const lignesRubrique = nbLignes(r.groupes);
                  const couleur = COULEURS[r.code] || COULEURS.PLANTATION;
                  let premiereRubrique = true;
                  return r.groupes.map((g, indexGroupe) => {
                    const fond = couleur.douces[indexGroupe % couleur.douces.length];
                    return (
                      <Fragment key={`${r.code}-${g.nom}`}>
                        {g.lignes.map((l, j) => {
                          const debutRubrique = premiereRubrique;
                          premiereRubrique = false;
                          const premiereDuTableau = ligneGlobale === 0;
                          ligneGlobale += 1;
                          return (
                            <tr key={`${l.designation}-${l.unite}`} className="border-b border-ink-100">
                              {debutRubrique && (
                                <th scope="rowgroup" rowSpan={lignesRubrique} className={`w-40 border-r border-ink-200 px-3 text-center text-sm font-semibold ${couleur.fort} ${couleur.texte}`}>{r.nom}</th>
                              )}
                              <td className={`px-3 py-2 text-ink-800 ${fond}`}>{l.designation}</td>
                              <td className={`px-3 py-2 text-right tabular-nums text-ink-600 ${fond}`}>{coutUnitaire(l)}</td>
                              <td className={`px-3 py-2 text-right tabular-nums text-ink-600 ${fond}`}>{nombre(l)}</td>
                              <td className={`px-2 py-2 text-xs text-ink-500 ${fond}`}>{l.unite_libelle}</td>
                              <td className={`px-3 py-2 text-right tabular-nums font-medium text-ink-900 ${fond}`}>{montant(l.cout_total)}</td>
                              {/* Coût / rubrique : un total pour toute la rubrique, ou un par catégorie (Prévisions) */}
                              {r.total_par_groupe && j === 0 && (
                                <td rowSpan={g.lignes.length} className={`w-40 border-l border-ink-200 px-3 text-center ${fond}`}>
                                  <span className="block text-2xs text-ink-500">{g.nom}</span>
                                  <span className="block font-semibold tabular-nums text-ink-900">{montant(g.total)}</span>
                                </td>
                              )}
                              {!r.total_par_groupe && debutRubrique && (
                                <td rowSpan={lignesRubrique} className={`w-40 border-l border-ink-200 px-3 text-center ${couleur.fort}`}>
                                  <span className="block font-semibold tabular-nums text-ink-900">{montant(r.total)}</span>
                                </td>
                              )}
                              {premiereDuTableau && (
                                <td rowSpan={total} className="w-40 border-l border-ink-200 bg-ink-50 px-3 text-center">
                                  <span className="block text-lg font-semibold tabular-nums text-ink-900" data-testid="rapport-total">{montant(donnees.total)}</span>
                                </td>
                              )}
                            </tr>
                          );
                        })}
                      </Fragment>
                    );
                  });
                })}
              </tbody>
            </table>
          </div>

          {/* Téléphone et tablette : une carte par rubrique, puis par catégorie */}
          <div className="divide-y divide-ink-200/70 lg:hidden">
            {donnees.rubriques.map((r) => (
              <section key={r.code} className={`px-4 py-4 ${(COULEURS[r.code] || COULEURS.PLANTATION).douces[0]}`}>
                <div className="flex items-baseline justify-between gap-3">
                  <h3 className="section-titre">{r.nom}</h3>
                  <span className="font-semibold tabular-nums text-ink-900">{formatFCFA(r.total)}</span>
                </div>
                {r.groupes.map((g) => (
                  <div key={g.nom} className="mt-3 rounded-xl border border-ink-200/70 p-3">
                    <p className="flex justify-between text-xs font-medium text-ink-500"><span>{g.nom}</span><span className="tabular-nums">{formatFCFA(g.total)}</span></p>
                    <ul className="mt-2 space-y-2">
                      {g.lignes.map((l) => (
                        <li key={`${l.designation}-${l.unite}`} className="flex items-start justify-between gap-3 text-sm">
                          <span className="min-w-0">
                            <span className="block text-ink-800">{l.designation}</span>
                            {l.nombre != null && <span className="block text-xs tabular-nums text-ink-500">{nombre(l)} {l.unite_libelle} × {coutUnitaire(l)}</span>}
                          </span>
                          <span className="shrink-0 tabular-nums text-ink-900">{montant(l.cout_total)}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </section>
            ))}
            <div className="bg-forest-50 px-4 py-3 text-sm">
              <p className="flex justify-between font-semibold text-ink-900"><span>Cumul</span><span className="tabular-nums">{formatFCFA(donnees.total)}</span></p>
            </div>
          </div>
        </>
      )}

      <div className="px-5 py-5 text-right text-sm text-ink-700 sm:px-8">
        <p>{lieu ? `Fait à ${lieu}, le ${formatDate(dateSignature)}` : `Fait le ${formatDate(dateSignature)}`}</p>
        <p className="mt-1 font-semibold text-ink-900">{signataire}</p>
      </div>

      {/* Situation des campements, sous la signature */}
      <div className="border-t border-ink-200/70 px-5 py-5 sm:px-8">
        <h3 className="section-titre">Situation des campements</h3>
        {!donnees.campements.length ? (
          <p className="mt-3 text-sm text-ink-500">Aucun campement concerné ce mois-ci.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-ink-200 text-xs text-ink-500">
                  <th className="py-2 pr-3 text-left font-medium">Campement</th><th className="px-3 py-2 text-right font-medium">Travaux du mois</th>
                  <th className="px-3 py-2 text-right font-medium">Payé</th><th className="py-2 pl-3 text-right font-medium">Reste à payer</th>
                </tr>
              </thead>
              <tbody>
                {donnees.campements.map((c) => (
                  <tr key={c.id} className="border-b border-ink-100">
                    <td className="py-2 pr-3"><span className="font-medium text-ink-800">{c.nom}</span>{c.responsable && <span className="block text-xs text-ink-500">{c.responsable}</span>}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{montant(c.du_mois)}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{montant(c.paye_mois)}</td>
                    <td className="py-2 pl-3 text-right font-semibold tabular-nums">{montant(c.reste)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Card>
  );
}
