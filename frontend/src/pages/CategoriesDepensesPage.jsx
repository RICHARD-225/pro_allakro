import { Tags } from 'lucide-react';
import ReferentielPage from '@/components/ReferentielPage';
import { categoriesDepensesService } from '@/services';
import { RUBRIQUES } from '@/constants';

export default function CategoriesDepensesPage() {
  return (
    <ReferentielPage
      title="Catégories de dépenses"
      subtitle="Une catégorie nouvelle peut aussi se taper directement dans la dépense"
      icon={Tags}
      service={categoriesDepensesService}
      itemLabel="Catégorie"
      placeholder="Ex : Carburant"
      fields={[{ key: 'rubrique', label: 'Rubrique du rapport', default: 'PLANTATION', options: RUBRIQUES }]}
    />
  );
}
