import { ListChecks } from 'lucide-react';
import ReferentielPage from '@/components/ReferentielPage';
import { activitesService } from '@/services';
import { UNITES } from '@/utils/unites';

export default function TypesTravauxPage() {
  return (
    <ReferentielPage
      title="Activités"
      subtitle="Une activité nouvelle peut aussi se taper directement à la saisie"
      icon={ListChecks}
      service={activitesService}
      itemLabel="Activité"
      placeholder="Ex : ÉLAGAGE"
      fields={[{ key: 'unite_par_defaut', label: 'Unité', default: 'plantes', options: UNITES }]}
    />
  );
}
