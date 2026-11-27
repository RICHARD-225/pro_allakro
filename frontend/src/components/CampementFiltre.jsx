import Select from '@/components/ui/Select';

/** Filtre « Tous les campements / un campement » (19 nov. 2026 : dépenses, achats et stock se suivent par campement). */
export default function CampementFiltre({ campements = [], value, onChange, className = 'w-full sm:w-44' }) {
  return (
    <Select
      value={value || ''}
      onChange={(e) => onChange(e.target.value)}
      options={campements.map((c) => ({ value: c.id, label: c.nom }))}
      placeholder="Campement"
      emptyLabel="Tous les campements"
      className={className}
    />
  );
}
