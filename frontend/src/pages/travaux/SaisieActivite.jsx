import { useEffect, useMemo, useRef, useState } from 'react';
import { Modal, Button, Input, Select, Autocomplete } from '@/components/ui';
import { normaliser } from '@/components/ui/Autocomplete';
import { travauxService } from '@/services';
import { useToast } from '@/contexts/ToastContext';
import { showServerErrors, today } from '@/utils/errors';
import { formatFCFA, formatNumber, formatPeriode } from '@/utils/format';
import { UNITES, UNITES_PLAFONNEES, nomUnite, parUnite } from '@/utils/unites';
import { TYPE_PAIEMENT_LABELS } from '@/constants';

const nombre = (v) => (v === '' || v == null ? 0 : Number(v));
// Choix « Autre » de la liste des activités : le nom de l'activité est alors précisé dans un champ à part
const AUTRE = 'AUTRE';
const CHOIX_AUTRE = [AUTRE];

// Même message que le serveur, propre à chaque unité (plants ou hectare : les seules unités plafonnées)
function messagePlafond(bloc, unite, quantite, d) {
  if (unite === 'ha') {
    return `Superficie dépassée : ${formatNumber(quantite)} ha saisis sur ${bloc.nom}, qui n'en compte que ${formatNumber(d.capacite)} ha `
      + `(déjà traités ce mois : ${formatNumber(d.deja)} ha ; reste ${formatNumber(d.reste)} ha).`;
  }
  return `Plants dépassés : ${formatNumber(quantite)} plants saisis sur ${bloc.nom}, qui n'en compte que ${formatNumber(d.capacite)} `
    + `(déjà traités ce mois : ${formatNumber(d.deja)} ; reste ${formatNumber(d.reste)}).`;
}

/**
 * Saisie d'une activité (demande du 16 nov. 2026 : simple, tout visible) :
 * campement, date (le mois en cours ou un mois passé), activité (tapée ou choisie : une activité nouvelle est créée à
 * l'enregistrement ; « Autre » avec un champ pour préciser), unité (plants, kg, ha, jours, m², litre), prix unitaire, puis
 * la quantité de chaque bloc. Montant = quantité × prix. La saisie est payée en totalité au responsable à l'enregistrement.
 * Plafond (plants ou superficie du bloc) pour les seules unités plants et hectare. Ce qui manque est signalé tout de suite.
 * travail : modification d'une saisie existante (un seul bloc), sinon nouvelle saisie.
 */
export default function SaisieActivite({ open, travail = null, onClose, onSaved, campements, activites }) {
  const toast = useToast();
  const modification = !!travail;
  const [form, setForm] = useState({ campement_id: '', activite: '', precision: '', date_travail: today(), unite: 'plantes', prix_unitaire: '', type_paiement: 'ESPECES' });
  const [dispo, setDispo] = useState({ cle: '', blocs: [] }); // restes reçus, avec le choix pour lequel ils valent
  const [lignes, setLignes] = useState({}); // { bloc_id: { coche, quantite } }
  const [erreurs, setErreurs] = useState({});
  const [chargement, setChargement] = useState(false);
  const [enCours, setEnCours] = useState(false);
  // Prix repris de la dernière saisie : remplacé si le choix change, jamais s'il a été tapé
  const prixPropose = useRef(false);

  // Ouverture : formulaire vide (nouvelle saisie) ou repris de la saisie modifiée
  useEffect(() => {
    if (!open) return;
    setForm(travail ? {
      campement_id: travail.campement_id, activite: travail.precision_requise ? AUTRE : travail.type_travail_libelle,
      precision: travail.precision_requise ? travail.activite : '',
      date_travail: travail.date_travail, unite: travail.unite, prix_unitaire: String(Number(travail.prix_unitaire)),
    } : { campement_id: '', activite: '', precision: '', date_travail: today(), unite: 'plantes', prix_unitaire: '', type_paiement: 'ESPECES' });
    setLignes(travail ? { [travail.bloc_id]: { coche: true, quantite: String(Number(travail.quantite)) } } : {});
    setDispo({ cle: '', blocs: [] });
    setErreurs({});
    prixPropose.current = false;
  }, [open, travail]);

  // Activités proposées pendant la frappe (actives), puis « Autre » en fin de liste
  const suggestions = useMemo(() => activites.filter((a) => a.actif && !a.precision_requise).map((a) => a.libelle), [activites]);
  const nomActivite = (form.activite || '').trim();
  // « Autre » : activité « AUTRE » du serveur, avec le nom précisé à côté
  const estAutre = normaliser(nomActivite) === normaliser(AUTRE);
  const activiteAutre = activites.find((a) => a.precision_requise);
  const precision = (form.precision || '').trim();
  const activiteConnue = estAutre ? null : activites.find((a) => normaliser(a.libelle) === normaliser(nomActivite));
  const plafonnee = UNITES_PLAFONNEES.includes(form.unite);
  const pret = form.campement_id && form.unite && form.date_travail;
  // Les restes ne valent que pour un campement, une activité, une unité et une date : jamais ceux d'un autre choix
  const cle = [form.campement_id, normaliser(nomActivite), normaliser(precision), form.unite, form.date_travail].join('|');
  // Saisie d'un mois passé : signalée (elle s'affiche avec ce mois-là)
  const moisPasse = form.date_travail && form.date_travail.slice(0, 7) < today().slice(0, 7);

  // Blocs du campement et reste à traiter de chacun (activité, unité et mois choisis) ; dernier prix de l'activité
  useEffect(() => {
    if (!open || !pret) return undefined;
    let annule = false;
    setChargement(true);
    const params = estAutre
      ? { type_travail_id: activiteAutre?.id, activite_autre: precision || undefined }
      : { activite: nomActivite || undefined };
    const attente = setTimeout(() => {
      travauxService.disponibilites({ campement_id: form.campement_id, unite: form.unite, date: form.date_travail, ...params })
        .then((r) => {
          if (annule) return;
          setDispo({ cle, blocs: r.blocs });
          // Nouvelle saisie : le prix de la dernière saisie de cette activité (même unité) est proposé, modifiable
          if (!modification && nomActivite && (prixPropose.current || !form.prix_unitaire)) {
            setForm((f) => ({ ...f, prix_unitaire: r.dernier_prix != null ? String(r.dernier_prix) : '' }));
            prixPropose.current = r.dernier_prix != null;
          }
        })
        .catch((err) => { if (!annule) showServerErrors(err, { toast }); })
        .finally(() => { if (!annule) setChargement(false); });
    }, (nomActivite && !activiteConnue) || estAutre ? 350 : 0); // nom en cours de frappe : on attend la fin de la saisie
    return () => { annule = true; clearTimeout(attente); };
  }, [open, pret, cle]); // eslint-disable-line react-hooks/exhaustive-deps

  // En modification, la saisie ne se compte pas elle-même (même activité, unité et mois que l'original)
  const propre = (d) => (modification && d.bloc_id === travail.bloc_id
    && (travail.precision_requise ? estAutre && normaliser(precision) === normaliser(travail.activite)
      : normaliser(nomActivite) === normaliser(travail.type_travail_libelle))
    && form.unite === travail.unite && form.date_travail?.slice(0, 7) === travail.date_travail.slice(0, 7) ? Number(travail.quantite) : 0);

  const blocs = useMemo(() => (dispo.cle === cle ? dispo.blocs : [])
    .filter((d) => !modification || d.bloc_id === travail.bloc_id)
    .map((d) => {
      const ligne = lignes[d.bloc_id] || { coche: false, quantite: '' };
      const q = nombre(ligne.quantite);
      if (!plafonnee) { // kg, jours, m², litre : pas de plafond
        return { ...d, reste: null, bloque: '', coche: ligne.coche, quantite: ligne.quantite, q,
          erreur: ligne.coche && !(q > 0) ? 'Saisissez la quantité.' : '' };
      }
      const deja = d.deja - propre(d);
      const situation = { ...d, deja, reste: Math.max(d.capacite - deja, 0) };
      let bloque = '';
      if (!modification && d.unite_imposee && d.unite_imposee !== form.unite) {
        bloque = `Déjà saisi en ${d.unite_imposee === 'ha' ? 'hectares' : 'plants'} ce mois-ci pour cette activité : gardez la même unité.`;
      } else if (!modification && situation.reste <= 0) {
        bloque = 'Tout est déjà traité ce mois-ci.';
      }
      let erreur = '';
      if (ligne.coche && !bloque) {
        if (!(q > 0)) erreur = 'Saisissez la quantité.';
        else if (q > situation.reste) erreur = messagePlafond(d, form.unite, q, situation);
      }
      return { ...situation, bloque, coche: ligne.coche && !bloque, quantite: ligne.quantite, q, erreur };
    }), [dispo, cle, lignes, form.unite, plafonnee, modification, travail]); // eslint-disable-line react-hooks/exhaustive-deps

  const prix = nombre(form.prix_unitaire);
  const coches = blocs.filter((b) => b.coche);
  const total = coches.reduce((s, b) => s + b.q * prix, 0);
  const erreurPrix = form.prix_unitaire !== '' && form.prix_unitaire != null && !(prix > 0) ? 'Le prix doit être supérieur à 0.' : '';

  // Ce qui manque encore, affiché en permanence (sans attendre « Enregistrer »)
  const manque = [
    !form.campement_id && 'le campement',
    !nomActivite && "l'activité",
    estAutre && !precision && "le nom de l'activité (Autre)",
    !(prix > 0) && 'le prix unitaire',
    form.campement_id && !coches.length && 'au moins un bloc',
  ].filter(Boolean);
  const valide = pret && nomActivite && (!estAutre || (precision && activiteAutre)) && coches.length > 0 && prix > 0
    && coches.every((b) => !b.erreur);

  const maj = (patch) => { setForm((f) => ({ ...f, ...patch })); setErreurs({}); };
  // Changer d'activité, d'unité ou de mois : les quantités cochées reprennent le nouveau reste (null = à reprendre)
  const majContexte = (patch) => { maj(patch); if (!modification) setLignes((l) => Object.fromEntries(Object.entries(l).map(([id, v]) => [id, { ...v, quantite: null }]))); };
  // Une activité = une seule unité : une activité connue propose la sienne ; en choisir une autre change celle de l'activité
  const choisirActivite = (texte) => {
    const connue = normaliser(texte) === normaliser(AUTRE) ? null : activites.find((a) => normaliser(a.libelle) === normaliser(texte));
    const unite = connue && UNITES.some((u) => u.value === connue.unite_par_defaut) ? connue.unite_par_defaut : form.unite;
    majContexte({ activite: texte, unite });
  };
  useEffect(() => {
    if (modification) return;
    setLignes((l) => {
      let change = false;
      const suite = { ...l };
      blocs.forEach((b) => {
        if (suite[b.bloc_id]?.coche && suite[b.bloc_id].quantite === null) {
          suite[b.bloc_id] = { coche: true, quantite: b.reste > 0 ? String(b.reste) : '' };
          change = true;
        }
      });
      return change ? suite : l;
    });
  }, [blocs, modification]);

  const cocher = (b, coche) => setLignes((l) => ({ ...l, [b.bloc_id]: { coche, quantite: coche && b.reste > 0 ? String(b.reste) : '' } }));
  const quantite = (b, valeur) => setLignes((l) => ({ ...l, [b.bloc_id]: { ...l[b.bloc_id], quantite: valeur } }));

  const enregistrer = async () => {
    if (!valide) return;
    setEnCours(true);
    const commun = {
      ...(estAutre ? { type_travail_id: activiteAutre.id, activite_autre: precision } : { activite: nomActivite }),
      date_travail: form.date_travail, unite: form.unite, prix_unitaire: prix,
    };
    try {
      if (modification) {
        const item = await travauxService.update(travail.id, { ...commun, quantite: coches[0].q });
        toast.success(`Saisie modifiée — ${formatFCFA(item.montant_total)}`);
      } else {
        const r = await travauxService.saisieGroupee({ ...commun, campement_id: form.campement_id,
          lignes: coches.map((b) => ({ bloc_id: b.bloc_id, quantite: b.q })), type_paiement: form.type_paiement });
        const n = r.travaux.length;
        toast.success(`${n} saisie${n > 1 ? 's' : ''} enregistrée${n > 1 ? 's' : ''} et payée${n > 1 ? 's' : ''} — ${formatFCFA(r.total)}`
          + (moisPasse ? ` (${formatPeriode(form.date_travail.slice(0, 7))})` : ''));
      }
      onSaved(form.date_travail);
    } catch (err) {
      // Erreurs par ligne (plafond…) : rattachées au bloc correspondant
      const champs = err?.fields || {};
      if (Array.isArray(champs.lignes)) {
        const parBloc = {};
        champs.lignes.forEach((e, i) => { if (e && Object.keys(e).length) parBloc[coches[i]?.bloc_id] = Object.values(e)[0]; });
        err.fields = { ...champs, lignes: undefined, parBloc };
      } else if (modification && (champs.quantite || champs.unite)) {
        err.fields = { ...champs, parBloc: { [travail.bloc_id]: champs.quantite || champs.unite } };
      }
      showServerErrors(err, { setFormErrors: setErreurs, toast });
    } finally {
      setEnCours(false);
    }
  };

  const optionsCampements = campements.filter((c) => c.actif || c.id === form.campement_id).map((c) => ({ value: c.id, label: c.nom }));
  const parBloc = erreurs.parBloc || {};

  return (
    <Modal
      open={open}
      onClose={onClose}
      size="xl"
      title={modification ? `Modifier la saisie — ${travail.bloc_nom}` : "Nouvelle saisie d'activité"}
      footer={(
        <>
          <span className="mr-auto text-sm tabular-nums" data-testid="saisie-etat">
            {manque.length
              ? <span className="text-earth-700">À compléter : {manque.join(', ')}.</span>
              : <span className="font-semibold text-ink-800">Total : {formatFCFA(total)}{modification ? '' : ` (${coches.length} bloc${coches.length > 1 ? 's' : ''})`}</span>}
          </span>
          <Button variant="outline" onClick={onClose}>Annuler</Button>
          <Button onClick={enregistrer} loading={enCours} disabled={!valide}>Enregistrer</Button>
        </>
      )}
    >
      <div className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <Select label="Campement" required value={form.campement_id || ''} disabled={modification}
            onChange={(e) => { maj({ campement_id: e.target.value }); setLignes({}); }}
            options={optionsCampements} placeholder="Choisir un campement…" error={erreurs.campement_id} />
          <Input label="Date" type="date" required max={today()} value={form.date_travail || ''}
            onChange={(e) => majContexte({ date_travail: e.target.value })} error={erreurs.date_travail}
            hint={moisPasse ? `Saisie sur ${formatPeriode(form.date_travail.slice(0, 7))}` : undefined} />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-[1fr_10rem_11rem] gap-3">
          <div className="space-y-3">
            <Autocomplete label="Activité" required value={form.activite || ''} onChange={choisirActivite} suggestions={suggestions}
              toujours={activiteAutre ? CHOIX_AUTRE : undefined}
              placeholder="Tapez ou choisissez" libelleNouveau="Nouvelle activité" error={erreurs.activite || erreurs.type_travail_id} />
            {estAutre && (
              <Input label="Préciser l'activité" required placeholder="Ex : Trouaison" value={form.precision || ''}
                onChange={(e) => majContexte({ precision: e.target.value })} error={erreurs.activite_autre} />
            )}
          </div>
          <Select label="Unité" required value={form.unite} options={UNITES}
            onChange={(e) => majContexte({ unite: e.target.value })} error={erreurs.unite}
            hint={activiteConnue && !activiteConnue.precision_requise && activiteConnue.unite_par_defaut !== form.unite
              ? `L'activité passera en ${nomUnite(form.unite)}` : undefined} />
          <Input label={`Prix (FCFA / ${parUnite(form.unite)})`} required type="number" min="0" step="any"
            inputMode="decimal" placeholder="Ex : 20" value={form.prix_unitaire ?? ''}
            onChange={(e) => { prixPropose.current = false; maj({ prix_unitaire: e.target.value }); }} error={erreurPrix || erreurs.prix_unitaire} />
        </div>

        {!form.campement_id ? (
          <p className="rounded-xl border border-dashed border-ink-200 px-3 py-4 text-center text-sm text-ink-500">Choisissez un campement : ses blocs s&apos;afficheront ici.</p>
        ) : chargement && !blocs.length ? (
          <p className="text-sm text-ink-500">Chargement des blocs…</p>
        ) : !blocs.length ? (
          <p className="text-sm text-ink-500">Aucun bloc actif dans ce campement.</p>
        ) : (
          <div className="rounded-xl border border-ink-100 divide-y divide-ink-100">
            <div className="hidden sm:grid grid-cols-[1fr_8rem_8rem_8rem] gap-3 px-3 py-2 text-xs font-medium text-ink-500">
              <span>Bloc</span><span className="text-right">{plafonnee ? 'Reste à traiter' : ''}</span>
              <span>Quantité ({nomUnite(form.unite)})</span><span className="text-right">Montant</span>
            </div>
            {blocs.map((b) => {
              const message = parBloc[b.bloc_id] || b.erreur || b.bloque;
              return (
                <div key={b.bloc_id} className={`px-3 py-2.5 ${b.bloque ? 'opacity-60' : ''}`} data-bloc={b.nom}>
                  <div className="grid grid-cols-[1fr_auto] sm:grid-cols-[1fr_8rem_8rem_8rem] gap-x-3 gap-y-1.5 items-center">
                    <label className="flex items-center gap-2 min-w-0 cursor-pointer">
                      <input type="checkbox" className="w-4 h-4 rounded-sm border-ink-300 text-forest-600 focus:ring-forest-400 shrink-0"
                        checked={b.coche} disabled={!!b.bloque || modification} onChange={(e) => cocher(b, e.target.checked)} />
                      <span className="min-w-0">
                        <span className="font-medium text-ink-800">{b.nom}</span>
                        <span className="block text-xs text-ink-500 tabular-nums">{formatNumber(b.superficie)} ha · {formatNumber(b.nombre_plantes)} plants</span>
                      </span>
                    </label>
                    <span className="text-right text-sm tabular-nums text-ink-600">
                      {plafonnee && <><span className="sm:hidden text-xs text-ink-500">Reste </span>{formatNumber(b.reste)} {nomUnite(form.unite)}</>}
                    </span>
                    <input type="number" min="0" step="any" inputMode="decimal"
                      aria-label={`Quantité, ${b.nom}`} disabled={!b.coche} value={b.coche ? (b.quantite ?? '') : ''}
                      onChange={(e) => quantite(b, e.target.value)}
                      className="input-base text-right tabular-nums col-span-1" />
                    <span className="text-right text-sm font-semibold tabular-nums text-ink-800">
                      {b.coche && b.q > 0 && prix > 0 ? formatFCFA(b.q * prix) : '—'}
                    </span>
                  </div>
                  {message && (
                    <p role={b.bloque ? undefined : 'alert'} className={`mt-1 text-xs ${b.bloque ? 'text-ink-500' : 'text-earth-700 font-medium'}`}>{message}</p>
                  )}
                </div>
              );
            })}
          </div>
        )}
        {!modification && (
          <div className="grid grid-cols-1 items-end gap-3 rounded-xl border border-ink-100 p-3 sm:grid-cols-2" data-testid="paiement-bloc">
            <Select label="Paiement au responsable" required value={form.type_paiement}
              options={Object.entries(TYPE_PAIEMENT_LABELS).map(([value, label]) => ({ value, label }))}
              onChange={(e) => maj({ type_paiement: e.target.value })} />
            <p className="text-sm text-ink-700 sm:pb-2.5" data-testid="paiement-saisie">
              Statut : <span className="font-medium text-leaf-700">Payée</span>{total > 0 ? ` (${formatFCFA(total)})` : ''}
            </p>
          </div>
        )}
      </div>
    </Modal>
  );
}
