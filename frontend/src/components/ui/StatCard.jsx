import { TrendingUp, TrendingDown, Minus } from 'lucide-react';
import { formatNumber } from '@/utils/format';

export default function StatCard({
  label,
  value,
  unit,
  evolution,
  evolutionLabel,
  icon: Icon,
  accent = 'forest',
  period,
  compact = false,
}) {
  const isUp = evolution > 0;
  const isDown = evolution < 0;

  const TrendIcon = isUp ? TrendingUp : isDown ? TrendingDown : Minus;
  const trendColor = isUp ? 'text-earth-600' : isDown ? 'text-leaf-600' : 'text-ink-400';

  const iconBg = {
    forest: 'bg-forest-50 text-forest-600',
    leaf: 'bg-leaf-50 text-leaf-600',
    olive: 'bg-olive-50 text-olive-600',
    sage: 'bg-sage-50 text-sage-600',
    earth: 'bg-earth-50 text-earth-600',
  }[accent] || 'bg-forest-50 text-forest-600';

  return (
    <div className={`card relative overflow-hidden ${compact ? 'p-4' : 'p-5'}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          {/* Le libellé passe à la ligne plutôt que d'être coupé */}
          <p className="text-[13px] font-medium leading-snug text-ink-500">{label}</p>
          <p className={`mt-1.5 font-semibold tracking-tight text-ink-900 tabular-nums ${compact ? 'text-xl xl:text-[22px]' : 'text-[26px] leading-8'}`}>
            {value}
            {unit && <span className="ml-1 text-sm font-normal text-ink-500">{unit}</span>}
          </p>
          {(evolution !== undefined || period) && (
            <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5">
              {evolution !== undefined && (
                <span className={`flex items-center gap-0.5 text-xs font-medium ${trendColor}`}>
                  <TrendIcon size={12} />
                  {isUp ? '+' : ''}{formatNumber(evolution)} %
                </span>
              )}
              {evolutionLabel && <span className="text-xs text-ink-500">{evolutionLabel}</span>}
              {period && !evolutionLabel && <span className="text-xs text-ink-500">{period}</span>}
            </div>
          )}
        </div>
        {Icon && (
          <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ring-1 ring-inset ring-black/5 ${iconBg}`}>
            <Icon size={18} />
          </div>
        )}
      </div>
    </div>
  );
}
