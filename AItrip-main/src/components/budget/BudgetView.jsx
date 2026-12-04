import React, { useState } from 'react';
import { Sliders, Sparkles, AlertTriangle, CheckCircle, HelpCircle } from 'lucide-react';

export function BudgetView({ budget }) {
  const initialTotal = Number(budget?.breakdown?.userBudget || budget?.total || 40000);
  const [targetBudget, setTargetBudget] = useState(initialTotal);

  if (!budget) return null;

  const bd = budget.breakdown || {};
  const confirmedTotal = Number(bd.confirmed_cost_total ?? budget.confirmedCostTotal ?? 0);
  const estimatedSupplements = Number(bd.estimated_cost_total ?? budget.estimatedCostTotal ?? 0);
  const projectedTotal = Number(bd.totalEstimated ?? (confirmedTotal + estimatedSupplements));
  const unknownCategories = bd.unknown_cost_categories || budget.unknownCostCategories || [];
  const confidence = bd.budget_confidence || budget.budgetConfidence || 'PARTIAL';
  const remainingAfterConfirmed = targetBudget - confirmedTotal;
  const remainingAfterProjected = targetBudget - projectedTotal;
  const confirmedPct = targetBudget > 0 ? Math.min(100, Math.round((confirmedTotal / targetBudget) * 100)) : 0;

  const categoryRows = (bd.categoryBreakdown && bd.categoryBreakdown.length > 0)
    ? bd.categoryBreakdown
    : (budget.categories || []).map((c) => ({
        category: c.category,
        amount: c.spent ?? c.allocated ?? 0,
        provenance: 'ESTIMATED',
        verified: false,
      }));

  const alternatives = bd.alternatives || budget.alternatives || [];

  return (
    <div className="space-y-8">
      {/* Top Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl bg-space-900/60 border border-white/10 backdrop-blur-md">
          <div className="text-[10px] font-mono tracking-widest text-slate-400 uppercase mb-1">
            USER TOTAL BUDGET
          </div>
          <div className="text-2xl font-black text-white font-mono">
            ₹{targetBudget.toLocaleString('en-IN')}
          </div>
          <div className="text-xs text-slate-400 mt-1 font-mono">
            Strict cap evaluated across full trip
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-space-900/60 border border-white/10 backdrop-blur-md">
          <div className="text-[10px] font-mono tracking-widest text-slate-400 uppercase mb-1">
            VERIFIED SUPPLIER COSTS
          </div>
          <div className="text-2xl font-black text-cyan-400 font-mono">
            ₹{confirmedTotal.toLocaleString('en-IN')}
          </div>
          <div className="text-xs text-cyan-300 mt-1 font-mono">
            {confirmedPct}% of budget verified via APIs
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-space-900/60 border border-white/10 backdrop-blur-md">
          <div className="text-[10px] font-mono tracking-widest text-slate-400 uppercase mb-1">
            REMAINING AFTER VERIFIED
          </div>
          <div className={`text-2xl font-black font-mono ${remainingAfterConfirmed >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
            {remainingAfterConfirmed >= 0 ? `₹${remainingAfterConfirmed.toLocaleString('en-IN')}` : `-₹${Math.abs(remainingAfterConfirmed).toLocaleString('en-IN')}`}
          </div>
          <div className="text-xs text-slate-300 mt-1 font-mono">
            Projected w/ local est.: {remainingAfterProjected >= 0 ? `+₹${remainingAfterProjected.toLocaleString('en-IN')}` : `-₹${Math.abs(remainingAfterProjected).toLocaleString('en-IN')}`}
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-space-900/60 border border-white/10 backdrop-blur-md">
          <div className="text-[10px] font-mono tracking-widest text-slate-400 uppercase mb-1">
            ESTIMATED LOCAL ALLOWANCES
          </div>
          <div className="text-2xl font-black text-amber-400 font-mono">
            ₹{estimatedSupplements.toLocaleString('en-IN')}
          </div>
          <div className="text-[11px] text-amber-300 mt-1 font-mono truncate" title={confidence}>
            {confidence}
          </div>
        </div>
      </div>

      {/* Unknown Cost Categories Warning */}
      {unknownCategories.length > 0 && (
        <div className="p-4 sm:p-5 rounded-2xl bg-amber-950/35 border border-amber-500/35 flex items-start gap-3 text-xs">
          <HelpCircle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <div className="font-mono font-bold text-amber-300 uppercase">
              UNVERIFIED / UNKNOWN COST CATEGORIES ({unknownCategories.length})
            </div>
            <p className="text-slate-300 leading-relaxed">
              These expenses cannot be confirmed via supplier APIs and are never silently marked as zero or confirmed:{' '}
              <span className="text-amber-200 font-medium">{unknownCategories.join(' • ')}</span>
            </p>
          </div>
        </div>
      )}

      {/* Interactive Budget Calibration Slider */}
      <div className="p-6 rounded-3xl bg-space-900/80 border border-white/10 backdrop-blur-md">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
          <div>
            <div className="flex items-center gap-2 text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono mb-1">
              <Sliders className="w-4 h-4 text-cyan-400" />
              <span>BUDGET HEADROOM SIMULATOR</span>
            </div>
            <p className="text-xs text-slate-300">
              Adjust your target spending ceiling locally to compare verified flight + hotel totals against headroom.
            </p>
          </div>
          <div className="text-xl font-black font-mono text-cyan-300">
            ₹{targetBudget.toLocaleString('en-IN')}
          </div>
        </div>

        <input
          type="range"
          min="10000"
          max={Math.max(120000, initialTotal * 2)}
          step="1000"
          value={targetBudget}
          onChange={(e) => setTargetBudget(Number(e.target.value))}
          className="w-full h-2 bg-space-950 rounded-lg appearance-none cursor-pointer accent-cyan-400"
        />
        <div className="flex justify-between text-[10px] font-mono text-slate-400 mt-2">
          <span>₹10,000</span>
          <span>Configured: ₹{initialTotal.toLocaleString('en-IN')}</span>
          <span>₹{Math.max(120000, initialTotal * 2).toLocaleString('en-IN')}</span>
        </div>
      </div>

      {/* Category Breakdown with Provenance */}
      <div className="p-6 sm:p-8 rounded-3xl bg-space-900/50 border border-white/10">
        <h3 className="text-base font-black text-white uppercase tracking-wider font-sans mb-6">
          ITEMIZED EXPENSE BREAKDOWN & PROVENANCE
        </h3>

        <div className="space-y-5">
          {categoryRows.map((cat, idx) => {
            const amount = Number(cat.amount || 0);
            const pct = targetBudget > 0 ? Math.round((amount / targetBudget) * 100) : 0;
            const prov = cat.provenance || (cat.verified ? 'VERIFIED' : 'ESTIMATED');
            return (
              <div key={`${cat.category}-${idx}`} className="space-y-2">
                <div className="flex flex-wrap justify-between items-center gap-2 text-xs sm:text-sm">
                  <div className="flex items-center gap-2">
                    {cat.verified ? (
                      <CheckCircle className="w-4 h-4 text-emerald-400 shrink-0" />
                    ) : prov === 'UNKNOWN' ? (
                      <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                    ) : (
                      <Sparkles className="w-4 h-4 text-cyan-400 shrink-0" />
                    )}
                    <span className="font-bold text-slate-200 font-sans">{cat.category}</span>
                    <span className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase ${
                      cat.verified
                        ? 'bg-emerald-500/20 text-emerald-300'
                        : prov === 'UNKNOWN'
                        ? 'bg-amber-500/20 text-amber-300'
                        : 'bg-white/10 text-slate-300'
                    }`}>
                      {prov}
                    </span>
                  </div>
                  <div className="font-mono text-slate-300">
                    {prov === 'UNKNOWN' && amount === 0 ? (
                      <span className="text-amber-300 font-bold">Unknown</span>
                    ) : (
                      <>
                        <span className="text-cyan-400 font-bold">₹{amount.toLocaleString('en-IN')}</span>
                        <span className="text-[11px] text-slate-400 ml-2">({pct}% of budget)</span>
                      </>
                    )}
                  </div>
                </div>

                <div className="h-2.5 w-full bg-space-950 rounded-full overflow-hidden p-0.5 border border-white/5">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${
                      cat.verified ? 'bg-gradient-to-r from-emerald-500 to-cyan-500' : 'bg-gradient-to-r from-cyan-500 to-blue-500'
                    }`}
                    style={{ width: `${Math.min(100, pct)}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Real Retrieved Alternatives Comparison Matrix */}
      {alternatives.length > 0 && (
        <div className="p-6 rounded-3xl bg-space-900/60 border border-white/10 space-y-4">
          <div className="text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono">
            VERIFIED FLIGHT + HOTEL COMBINATIONS
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {alternatives.map((alt, i) => (
              <div key={i} className="p-4 rounded-2xl bg-white/5 border border-white/10 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-cyan-300 uppercase">{alt.tierLabel}</span>
                  <span className={`px-2 py-0.5 rounded font-mono text-[10px] ${
                    alt.withinUserBudget ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'
                  }`}>
                    {alt.withinUserBudget ? 'Within Budget' : 'Over Cap'}
                  </span>
                </div>
                <div className="font-bold text-white truncate">{alt.flightLabel}</div>
                <div className="text-slate-300 truncate">{alt.hotelName} ({alt.hotelRoomType})</div>
                <div className="pt-2 border-t border-white/10 flex justify-between font-mono">
                  <span className="text-slate-400">{alt.stops === 0 ? 'Nonstop' : `${alt.stops} Stop(s)`}</span>
                  <span className="text-emerald-400 font-black">₹{Number(alt.combinedCoreINR).toLocaleString('en-IN')}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Honest Disclaimer Banner */}
      <div className="p-5 rounded-2xl bg-cyan-950/30 border border-cyan-500/20 flex items-start gap-4">
        <Sparkles className="w-5 h-5 text-cyan-400 shrink-0 mt-0.5" />
        <div className="text-xs space-y-1">
          <div className="font-bold text-cyan-300 uppercase tracking-wider font-mono">
            BUDGET AGENT DISCLOSURE
          </div>
          <p className="text-slate-300 leading-relaxed font-sans">
            {bd.disclaimer || 'Verified costs come strictly from live supplier APIs; unverified allowances are separated transparently.'}
          </p>
        </div>
      </div>
    </div>
  );
}
