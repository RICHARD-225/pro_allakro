import { useEffect, useState } from 'react';
import { reglagesRapportsService } from '@/services';

/**
 * « Fait à … » et signataire des rapports imprimés : enregistrés sur le serveur (Paramètres), donc les mêmes sur tous les
 * postes. `charge` passe à vrai une fois la réponse reçue (valeurs vides si elle échoue).
 */
export function useReglagesRapports() {
  const [reglages, setReglages] = useState({ lieu: '', signataire: '' });
  const [charge, setCharge] = useState(false);
  useEffect(() => {
    let annule = false;
    reglagesRapportsService.get()
      .then((r) => { if (!annule) setReglages(r); })
      .catch(() => undefined)
      .finally(() => { if (!annule) setCharge(true); });
    return () => { annule = true; };
  }, []);
  return { ...reglages, charge };
}
