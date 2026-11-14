
import { Ambulance, Clock, MapPin } from 'lucide-react';
import type { Emergency } from '../types';

export default function EmergencyStatus({ e }: { e: Emergency }) {
  const etaSec = Number.isFinite(e.etaSec) && e.etaSec > 0 ? e.etaSec : 0;
  const etaMins = Math.floor(etaSec / 60);
  const etaRemSec = Math.floor(etaSec % 60);
  const etaDisplay = etaSec > 0 ? `${etaMins}m ${etaRemSec}s` : '--';
  const progress = Number.isFinite(e.progressPct) ? Math.max(0, Math.min(100, e.progressPct)) : 0;
  const speed = Number.isFinite(e.speedKmh) ? Math.max(0, e.speedKmh) : 0;

  return (
    <div className="rounded-xl border border-red-500/40 bg-red-500/5 p-4 sm:p-5">
      <div className="flex items-center gap-2">
        <Ambulance className="h-5 w-5 text-danger" aria-hidden />
        <h3 className="font-semibold text-white">{e.ambulanceId || 'AMB-??'} — {(e.status || 'REQUESTED').replaceAll('_', ' ').toUpperCase()}</h3>
      </div>
      <p className="mt-2 flex items-center gap-1.5 text-sm text-slate2">
        <MapPin className="h-4 w-4" /> Route {(e.route || []).join(' → ') || 'J1 → J2 → J4'} · now at {e.currentJunction || '--'}, next {e.nextJunction || '--'}
      </p>
      <p className="mt-1 flex items-center gap-1.5 text-sm text-slate2">
        <Clock className="h-4 w-4" /> ETA {etaDisplay} · {speed} km/h
      </p>
      <div className="mt-3 h-2 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100} aria-label="Route progress">
        <div className="h-full bg-danger transition-all" style={{ width: `${progress}%` }} />
      </div>
      <p className="mt-1 text-right text-xs text-slate2">{progress}% of route complete</p>
    </div>
  );
}
