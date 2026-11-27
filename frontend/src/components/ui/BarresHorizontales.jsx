import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts';
import { useStyleGraphique } from '@/hooks/useStyleGraphique';
import { formatFCFA, formatNumber } from '@/utils/format';

const milliers = (v) => (Math.abs(v) >= 1000000 ? `${formatNumber(Math.round(v / 100000) / 10)} M` : `${formatNumber(Math.round(v / 1000))} k`);
// Les libellés longs passent sur deux lignes ; au-delà, ils sont coupés proprement
const MAX_CARACTERES = 36;
const couper = (texte) => (texte.length > MAX_CARACTERES ? `${texte.slice(0, MAX_CARACTERES - 1)}…` : texte);

/**
 * Barres horizontales : libellés des catégories à gauche (sur deux lignes si besoin), lisibles à toutes les largeurs
 * (ni texte incliné, ni libellé coupé au bord). Montants en FCFA.
 * data : [{ name, …valeurs }]
 * series : [{ cle, nom, couleur }] — plusieurs séries = barres groupées avec légende (ex. prévu / réalisé).
 * empile : les séries s'empilent sur une seule barre par ligne (ex. coût d'un bloc réparti par activité).
 */
export default function BarresHorizontales({ data, series, empile = false }) {
  const style = useStyleGraphique();
  const groupees = series.length > 1 && !empile;
  const hauteur = Math.max(140, data.length * (groupees ? 44 : 32) + (series.length > 1 ? 60 : 28));

  return (
    <ResponsiveContainer width="100%" height={hauteur}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 20, left: 4, bottom: 0 }} barGap={2}>
        <CartesianGrid strokeDasharray="3 3" stroke={style.grille} horizontal={false} />
        <XAxis type="number" tick={style.axe} axisLine={false} tickLine={false} tickFormatter={milliers} />
        <YAxis type="category" dataKey="name" tick={style.axe} axisLine={false} tickLine={false} width={124} tickFormatter={couper} />
        <Tooltip contentStyle={style.infoBulle} formatter={(v) => formatFCFA(v)} cursor={{ fill: style.survol }} />
        {series.length > 1 && (
          <Legend iconType="circle" wrapperStyle={{ fontSize: '12px' }}
            formatter={(valeur) => <span style={{ color: style.axe.fill }}>{valeur}</span>} />
        )}
        {series.map((s, i) => (
          <Bar key={s.cle} dataKey={s.cle} name={s.nom} fill={s.couleur} maxBarSize={groupees ? 12 : 18}
            stackId={empile ? 'pile' : undefined}
            radius={!empile || i === series.length - 1 ? [0, 4, 4, 0] : 0} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
