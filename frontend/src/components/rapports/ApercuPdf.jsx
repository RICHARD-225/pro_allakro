import { useCallback, useEffect, useRef, useState } from 'react';
import { Download, Loader2 } from 'lucide-react';
import { Button, Modal } from '@/components/ui';
import { enregistrerFichier } from '@/api/client';
import { useToast } from '@/contexts/ToastContext';
import { showServerErrors } from '@/utils/errors';

/**
 * Aperçu d'un document PDF à l'écran, avant de le télécharger ou de l'imprimer (30 nov. 2026). Le PDF est demandé au serveur
 * une seule fois : « Télécharger » enregistre ce même fichier, sans seconde requête.
 *
 *   const { voir, dialogue } = useApercuPdf();
 *   <Button onClick={() => voir('Fiche des travaux', () => service.voirFiche(params))}>Aperçu</Button>
 *   {dialogue}
 */
export function useApercuPdf() {
  const toast = useToast();
  const [etat, setEtat] = useState(null); // null | { titre, chargement, fichier, url }
  const courant = useRef(0);

  const liberer = (url) => { if (url) URL.revokeObjectURL(url); };
  const fermer = useCallback(() => {
    courant.current += 1;
    setEtat((e) => { liberer(e?.url); return null; });
  }, []);
  useEffect(() => () => { courant.current += 1; }, []);

  const voir = useCallback(async (titre, charger) => {
    const numero = courant.current + 1;
    courant.current = numero;
    setEtat((e) => { liberer(e?.url); return { titre, chargement: true, fichier: null, url: null }; });
    try {
      const fichier = await charger();
      if (courant.current !== numero) return;
      setEtat({ titre, chargement: false, fichier, url: URL.createObjectURL(fichier.blob) });
    } catch (err) {
      if (courant.current !== numero) return;
      setEtat(null);
      showServerErrors(err, { toast });
    }
  }, [toast]);

  const dialogue = <ApercuPdf etat={etat} onClose={fermer} />;
  return { voir, dialogue };
}

export default function ApercuPdf({ etat, onClose }) {
  const fichier = etat?.fichier;
  return (
    <Modal
      open={!!etat}
      onClose={onClose}
      size="xl"
      title={etat ? `Aperçu · ${etat.titre}` : ''}
      footer={(
        <>
          <Button variant="outline" onClick={onClose}>Fermer</Button>
          <Button disabled={!fichier} onClick={() => enregistrerFichier(fichier.blob, fichier.filename)}>
            <Download size={16} /> Télécharger le PDF
          </Button>
        </>
      )}
    >
      {etat?.chargement && (
        <div className="flex h-[60vh] flex-col items-center justify-center gap-3 text-sm text-ink-500" role="status">
          <Loader2 size={22} className="animate-spin text-forest-600" /> Préparation du document…
        </div>
      )}
      {etat?.url && (
        <>
          <iframe title={`Aperçu ${etat.titre}`} src={`${etat.url}#toolbar=0&navpanes=0`} data-testid="apercu-pdf"
            className="h-[64vh] w-full rounded-lg border border-ink-200 bg-ink-50 sm:h-[68vh]" />
          <p className="mt-2 text-xs text-ink-500">Le document s'affiche tel qu'il sera imprimé. Si rien n'apparaît sur ce téléphone, utilisez « Télécharger le PDF ».</p>
        </>
      )}
    </Modal>
  );
}
