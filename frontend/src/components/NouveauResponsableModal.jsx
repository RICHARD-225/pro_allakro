import { useEffect, useState } from 'react';
import { Modal, Input, Button } from '@/components/ui';
import { useToast } from '@/contexts/ToastContext';
import { personnesService } from '@/services';
import { showServerErrors } from '@/utils/errors';

const VIDE = { prenom: '', nom: '', telephone: '', actif: true };

/**
 * Responsable de campement (refonte client) : prénom, nom et téléphone, sans compte de connexion. C'est à lui que sont
 * versés les paiements du campement (reçu à son nom). Sans `personne` : nouveau responsable ; avec : modification
 * (depuis le Personnel). onCree reçoit { id, nom, personne }.
 */
export default function NouveauResponsableModal({ open, onClose, onCree, personne = null }) {
  const toast = useToast();
  const modification = !!personne;
  const [form, setForm] = useState(VIDE);
  const [erreurs, setErreurs] = useState({});
  const [enCours, setEnCours] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm(personne ? { prenom: personne.prenom || '', nom: personne.nom || '', telephone: personne.telephone || '', actif: personne.actif !== false } : VIDE);
    setErreurs({});
  }, [open, personne]);

  const fermer = () => { setForm(VIDE); setErreurs({}); onClose(); };

  const valider = () => {
    const e = {};
    if (!form.prenom.trim()) e.prenom = 'Le prénom est obligatoire';
    if (!form.nom.trim()) e.nom = 'Le nom est obligatoire';
    setErreurs(e);
    return Object.keys(e).length === 0;
  };

  const enregistrer = async () => {
    if (!valider()) return;
    setEnCours(true);
    const donnees = { prenom: form.prenom.trim(), nom: form.nom.trim(), telephone: form.telephone.trim() };
    try {
      const resultat = modification
        ? await personnesService.update(personne.id, { ...donnees, actif: form.actif })
        : await personnesService.create(donnees);
      toast.success(modification ? `${resultat.nom_complet} modifié(e)` : `Responsable ${resultat.nom_complet} enregistré`);
      onCree({ id: resultat.id, nom: resultat.nom_complet, personne: resultat });
      fermer();
    } catch (err) {
      showServerErrors(err, { setFormErrors: setErreurs, toast });
    } finally {
      setEnCours(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={fermer}
      title={modification ? `Modifier ${personne.nom_complet}` : 'Nouveau responsable'}
      size="sm"
      footer={(
        <>
          <Button variant="outline" onClick={fermer}>Annuler</Button>
          <Button onClick={enregistrer} loading={enCours}>Enregistrer</Button>
        </>
      )}
    >
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input label="Prénom" required value={form.prenom} onChange={(e) => setForm({ ...form, prenom: e.target.value })} error={erreurs.prenom} />
          <Input label="Nom" required value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} error={erreurs.nom} />
        </div>
        <Input label="Téléphone" type="tel" placeholder="Ex: 07 00 00 00 00" value={form.telephone}
          onChange={(e) => setForm({ ...form, telephone: e.target.value })} error={erreurs.telephone} />
        {modification && (
          <label className="flex items-center gap-2 text-sm text-ink-700">
            <input type="checkbox" checked={form.actif} onChange={(e) => setForm({ ...form, actif: e.target.checked })}
              className="h-4 w-4 rounded-sm border-ink-300 text-forest-600" />
            Personne active
          </label>
        )}
      </div>
    </Modal>
  );
}
