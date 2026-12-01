import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { abonnerChargement, operationsEnCours } from '@/utils/chargement';

const DELAI_AFFICHAGE = 250; // une opération rapide n'affiche rien (pas de clignotement)
const DUREE_FIN = 380;
const DELAI_MESSAGE = 5000; // au-delà, message « Connexion au serveur, quelques secondes… »

/**
 * Barre de progression fine en haut de l'écran : elle apparaît quand une opération dépasse 250 ms (requête à l'API, chargement
 * d'une page), avance en continu, puis se remplit et s'efface à la fin.
 */
export default function ChargementGlobal() {
  const enCours = useSyncExternalStore(abonnerChargement, operationsEnCours) > 0;
  const [etat, setEtat] = useState('repos'); // repos | cours | fin
  const minuteur = useRef(null);

  useEffect(() => {
    clearTimeout(minuteur.current);
    if (enCours) {
      minuteur.current = setTimeout(() => setEtat('cours'), etat === 'cours' ? 0 : DELAI_AFFICHAGE);
    } else if (etat === 'cours') {
      setEtat('fin');
      minuteur.current = setTimeout(() => setEtat('repos'), DUREE_FIN);
    } else if (etat !== 'fin') {
      setEtat('repos');
    }
    return () => clearTimeout(minuteur.current);
  }, [enCours]); // eslint-disable-line react-hooks/exhaustive-deps

  // Serveur qui se réveille (hébergement gratuit) : si l'attente dure plus de 5 s sans interruption, on le dit à l'utilisateur
  // pour qu'il patiente au lieu de croire que l'application est en panne. Le message disparaît dès que tout est terminé.
  const [lent, setLent] = useState(false);
  useEffect(() => {
    if (!enCours) { setLent(false); return undefined; }
    const attente = setTimeout(() => setLent(true), DELAI_MESSAGE);
    return () => clearTimeout(attente);
  }, [enCours]);

  if (etat === 'repos' && !lent) return null;
  return (
    <>
      {etat !== 'repos' && (
        <div className="barre-chargement" data-etat={etat} role="progressbar" aria-label="Chargement en cours" aria-busy={etat === 'cours'}>
          <div className="barre-chargement__piste" />
        </div>
      )}
      {lent && (
        <div role="status" aria-live="polite" data-testid="connexion-lente"
          className="pointer-events-none fixed inset-x-0 top-3 z-[100] flex justify-center px-4">
          <p className="flex items-center gap-2 rounded-full border border-ink-200 bg-white px-4 py-2 text-sm text-ink-700 shadow-soft-lg">
            <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-forest-200 border-t-forest-600" aria-hidden="true" />
            Connexion au serveur, quelques secondes…
          </p>
        </div>
      )}
    </>
  );
}
