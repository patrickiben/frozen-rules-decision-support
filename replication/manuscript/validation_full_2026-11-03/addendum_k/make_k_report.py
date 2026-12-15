"""Generate private K manuscript fragments only after exact independent PASS."""
from pathlib import Path
import hashlib,json,math
H=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
q=json.loads((H/'INDEPENDENT_QC.json').read_text());r=json.loads((H/'RESULTS.json').read_text())
assert q['status']=='PASS' and q['results_sha256']==sha(H/'RESULTS.json')
assert q['producer_sha256']==sha(H/'independent_k_qc.py')
assert q['selection_sha256']==sha(H/'SELECTION_FREEZE.json')
assert q['confirmation']['summary_sha256']==sha(H/'confirmation/summary.json')
def number(x,signed=False):
 s=f'{x:+.4f}' if signed else f'{x:.4f}'
 return s.replace('-','$-$').replace('+','$+$')
def interval(v):return number(v['ci95'][0],True)+' to '+number(v['ci95'][1],True)
primary=r['families']['shared']['contrasts']['pooled'];keyed=r['families']['shared']['contrasts']['keyed'];transport=r['families']['primary_mean']['contrasts']['keyed']
macros={'KSharedPooledDifference':number(primary['mean'],True),'KSharedPooledCI':interval(primary),'KSharedPooledMCSE':number(primary['mcse']),
'KSharedKeyedDifference':number(keyed['mean'],True),'KSharedKeyedCI':interval(keyed),'KPrimaryKeyedDifference':number(transport['mean'],True),'KPrimaryKeyedCI':interval(transport)}
(H/'numbers.tex').write_text('% Generated only after exact independent raw QC.\n'+'\n'.join('\\newcommand{\\'+name+'}{'+value+'}' for name,value in macros.items())+'\n')
rows=[]
for fam,label in [('shared','Shared'),('null','Null'),('context','Context'),('drift','Recurring drift'),('primary_mean','Null/context/drift mean')]:
 f=r['families'][fam];rows.append(label+' & '+' & '.join(number(f['means'][a]['mean']) for a in ['full','pooled','keyed'])+' & '+number(f['contrasts']['pooled']['mean'],True)+' & '+interval(f['contrasts']['pooled'])+' \\\\')
(H/'table_k.tex').write_text('\n'.join(rows)+'\n')
(H/'PROPOSED_k_methods.tex').write_text(r'''\subsubsection{Addendum K: the ordinary-pooling alternative}\label{sec:method-k}

J's shared-family advantage raised a specific baseline question: could an ordinary learner obtain the same benefit by pooling chosen feedback across domains? We tested this retrospectively motivated hypothesis in a separately frozen fresh simulation. The J full configuration stayed fixed. Eight simple candidates crossed global versus domain-keyed cells, centered discounted Beta versus centered residual EMA, and rates .03 versus .1. Their information, exact allocation, contrast questions and total correction bound matched J's simple arms. Four new shared-family development seeds selected pooled and keyed configurations separately; neither primary-family outcomes nor confirmation outcomes entered selection. Confirmation used 48 new seed blocks, 240 episodes and four families per arm. The new primary contrast was full minus selected pooled simple in shared; null, context and recurring drift were transportability comparisons. A paired 20,000-resample seed bootstrap and a lower-limit margin of .01 were fixed before confirmation. Appendix~\ref{app:k} gives the precision plan and complete comparisons. K does not alter I or J's evidence.
''')
(H/'PROPOSED_k_results.tex').write_text(r'''\subsubsection{A stronger pooled comparator for the shared family}\label{sec:res-k}

Shared-family development selected a pooled residual EMA at rate .1 and a keyed discounted Beta mean at rate .1. On 48 fresh seed blocks, full minus pooled simple was \KSharedPooledDifference\ expected-net units per episode (95\% CI \KSharedPooledCI; Monte Carlo SE \KSharedPooledMCSE). This did not meet the pre-specified .01 superiority margin, and the interval does not establish equivalence or pooled superiority. Full still exceeded the keyed reference in shared (\KSharedKeyedDifference; \KSharedKeyedCI). Thus ordinary pooling removes the established advantage over the stronger comparator on this endpoint. It does not identify which full-system component shares useful information. Across null, context and recurring drift, full remained below keyed simple (\KPrimaryKeyedDifference; \KPrimaryKeyedCI), while global pooling performed worse when domains disagreed (Appendix~\ref{app:k}). I's negative result and J's successful repair, residual primary deficit and original shared-family contrast remain unchanged.
''')
(H/'PROPOSED_k_appendix.tex').write_text(r'''\section{Stronger-baseline addendum K}\label{app:k}

This is a new certificate for a post hoc question, with a protocol and code freeze before its own fresh development data and a selection freeze before its own confirmation. It is not a retrospective pooled-baseline control for J. Development seeds were 500000--500003; confirmation seeds were 600000--600047. Candidate ties within $10^{-12}$ followed the declared Beta .03, Beta .1, EMA .03, EMA .1 order within each pooling scope. All policies used the same public Max audit and feedback guards, and only the chosen observed report updated a cell. No family label, hidden preference or unchosen outcome was supplied. A global cell is keyed by action only, whereas a keyed cell also includes the visible domain. The fixed J keyed reference and the newly selected keyed arm were identical and produced identical numerical histories.

The 48-seed size targeted Monte Carlo SE near .005 from J's spent shared-family estimate, .00608 at 32 seeds, scaled by $\sqrt{32/48}$. This was a planning approximation, not a stopping rule. Confirmation retained all 768 histories and 184,320 episodes. The achieved paired MCSE for the primary contrast was \KSharedPooledMCSE. Mean and paired-contrast MCSEs for every arm and family are in the accompanying uncertainty ledger; inference uses complete seed blocks, never episodes as independent replicates. Only the shared full-minus-pooled comparison is primary. Other intervals are pointwise descriptive and do not create a broad superiority claim.

\begin{table}[htbp]
\centering
\caption{K expected net utility. Pooled is the selected global residual EMA; keyed is the selected discounted Beta learner and the identical J reference. Differences are full minus pooled; only the shared row is primary. All rows have 48 independent seed blocks.}
\label{tab:k}
\scriptsize
\begin{tabular}{@{}lrrrrl@{}}
\toprule
Family & Full & Pooled & Keyed & Difference & 95\% CI\\
\midrule
\tablerows{validation_full_2026-11-03/addendum_k/table_k.tex}
\bottomrule
\end{tabular}
\end{table}

No arm had a forbidden attempt, invalid allocation or Max fallback in this confirmation. This is a finite symbolic-world result, not physical safety. A separate scorer reconstructed every raw episode, exact exogenous pairing, chosen reports, simple updates, audit contracts, complete file matrices, development selection and paired statistics; its receipt binds these results to source and data hashes. The same independent implementation was calibrated with valid cases and deliberately invalid allocations, missing audits and wrong regression states. These are internal checks, not external replication.

The pooled challenger was selected for shared preferences and therefore need not be competitive when domains disagree. The result supports the ordinary-pooling alternative to interpreting J's secondary gain as evidence for its richer architecture. It does not exhaust hierarchical shrinkage, other simple models or other worlds. Full's initialized model, task fixture, synthetic response and correction bound remain fixed; neither uncertainty over those choices nor deployment efficacy is estimated. The original studies and all K files remain private.
''')
summary=json.loads((H/'confirmation/summary.json').read_text())['rows'];ledger=[]
for arm in sorted({x['arm_name'] for x in summary}):
 for fam in ['shared','null','context','drift','primary_mean']:
  fs=['null','context','drift'] if fam=='primary_mean' else [fam]
  for metric in ['net_value','expected_value','realized_value','realized_net','questions','quality','resource_units']:
   v=[sum(x['metrics'][metric] for x in summary if x['arm_name']==arm and x['seed']==seed and x['family'] in fs)/len(fs) for seed in range(600000,600048)]
   mean=math.fsum(v)/48;mcse=math.sqrt(math.fsum((x-mean)**2 for x in v)/47/48)
   ledger.append(dict(study='K',arm=arm,family=fam,metric=metric,mean=mean,mcse=mcse,independent_replicates=48,unit='complete paired seed history; families averaged within seed'))
(H/'UNCERTAINTY.json').write_text(json.dumps({'summary_sha256':sha(H/'confirmation/summary.json'),'rows':ledger},indent=2)+'\n')
manifest={'generated_from':sha(H/'RESULTS.json'),'independent_qc_sha256':sha(H/'INDEPENDENT_QC.json'),'producer_sha256':sha(__file__),'artifacts':{p.name:sha(p) for p in [H/'numbers.tex',H/'table_k.tex',H/'PROPOSED_k_methods.tex',H/'PROPOSED_k_results.tex',H/'PROPOSED_k_appendix.tex',H/'UNCERTAINTY.json']}}
(H/'REPORT_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('K fragments/table/macros generated from independently verified results;140 mean MCSEs.')
