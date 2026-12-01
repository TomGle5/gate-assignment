from pathlib import Path
import pandas as pd
import numpy as np
from matplotlib.patches import Patch
import matplotlib.pyplot as plt

folder = Path(__file__).resolve().parent
sizes = pd.read_csv(folder / 'Model_Size_Reconstructed.csv')
sizes['Analysis'] = sizes['Analysis'].str.strip().str.title()
sizes = sizes[sizes.Analysis.isin(['Aircraft','Transfer','Gate','Delay'])].copy()
keys = ['Analysis','Parameter','Seed']
if sizes.duplicated(keys).any():
    raise ValueError('Duplicate model-size configurations')
expected = {'Aircraft': range(10,51,2), 'Transfer': range(0,101,10),
            'Gate': range(23), 'Delay': range(0,61,5)}
for name, values in expected.items():
    wanted = {(p,s) for p in values for s in range(42,52)}
    found = set(sizes.loc[sizes.Analysis==name,['Parameter','Seed']].itertuples(index=False,name=None))
    if wanted != found:
        raise ValueError(f'{name}: missing {wanted-found}; unexpected {found-wanted}')

def plot(data,x,y,xlabel,ylabel,name):
    stats = data.groupby(x)[y].agg(['mean','min','max'])
    fig,ax = plt.subplots(figsize=(5.5,5.5))
    ax.plot(stats.index,stats['mean'],marker='o',markersize=5,linewidth=2,color='tab:blue',label='Mean')
    ax.fill_between(stats.index.to_numpy(),stats['min'].to_numpy(),stats['max'].to_numpy(),color='tab:blue',alpha=.2,label='Min-Max Range')
    ax.scatter(data[x],data[y],color='tab:blue',s=15,alpha=.5,label='Individual Seeds',zorder=3)
    titles = {'Final_Aircraft_Size':'Number of Decision Variables for Number of Flights',
              'Final_Transfer_Size':'Number of Auxiliary Variables for Transfer Passenger Percentage',
              'Final_Delay_Size':'Gate Incompatibility Constraints vs. Maximum Delay',
              'Final_Transfer_Runtime':'Computational Runtime for Transfer Passenger Percentage'}
    ax.set(xlabel=xlabel,ylabel=ylabel)
    ax.set_title(titles.get(name,ylabel),fontsize=9.5)
    ticks=stats.index.to_numpy()
    ax.set_xticks(ticks)
    ax.tick_params(axis='x',labelsize=8)
    pad=5 if 'Delay' in name else (5 if 'Transfer' in name else 2)
    ax.set_xlim(ticks.min()-pad,ticks.max()+pad)
    ax.grid(True,alpha=.3); ax.legend(); ax.set_box_aspect(1); fig.tight_layout()
    fig.savefig(folder / (name+'.png'),dpi=300)
    plt.close(fig)

def plot_gate(data):
    stats=data.groupby('Parameter')['Variable reduction'].agg(['mean','min','max'])
    x=stats.index.to_numpy(); positions=np.arange(len(x))
    colors=['grey' if g==0 else 'tab:blue' if g<=5 else 'tab:orange' if g<=10 else 'tab:red' if g in (16,17) else 'tab:green' for g in x]
    fig,ax=plt.subplots(figsize=(10,5.5))
    ax.bar(positions,stats['mean'],color=colors,alpha=.75,yerr=[np.maximum(0,stats['mean']-stats['min']),np.maximum(0,stats['max']-stats['mean'])],capsize=3,error_kw={'elinewidth':.8,'capthick':.8})
    for pos,g in zip(positions,x):
        vals=data.loc[data.Parameter==g,'Variable reduction']
        ax.scatter(np.full(len(vals),pos),vals,color='black',s=10,alpha=.4,zorder=3)
    ax.set_xticks(positions,['None' if g==0 else str(g) for g in x])
    ax.set(xlabel='Inoperable gate',ylabel='Reduction in decision variables [%]')
    ax.set_title('Reduction in Decision Variables per Inoperable Gate',fontsize=11)
    ax.axhline(0,color='black',linewidth=.8); ax.grid(axis='y',alpha=.3)
    ax.legend(handles=[Patch(facecolor=c,label=l) for c,l in [('grey','Baseline'),('tab:blue','Non-Schengen wide-body'),('tab:orange','Non-Schengen narrow-body'),('tab:red','Schengen wide-body'),('tab:green','Schengen narrow-body')]],fontsize=8)
    fig.tight_layout(); fig.savefig(folder/'Final_Gate_Size.png',dpi=300); plt.close(fig)

for name,col,xlabel,ylabel in [
    ('Aircraft','V','Number of flights','Number of decision variables'),
    ('Transfer','y','Planned transfer share [%]','Number of auxiliary variables'),
    ('Delay','C2','Maximum delay [min]','Gate incompatibility constraints')]:
    plot(sizes[sizes.Analysis==name],'Parameter',col,xlabel,ylabel,f'Final_{name}_Size')
gate = sizes[sizes.Analysis=='Gate'].copy()
base = gate[gate.Parameter==0].set_index('Seed').V
gate['Variable reduction'] = 100*(1-gate.V/gate.Seed.map(base))
plot_gate(gate)
summary = sizes.groupby(['Analysis','Parameter'])[['x','y','V','C','C2','T','actual','planned']].agg(['mean','min','max'])
summary.columns = ['_'.join(c) for c in summary.columns]
summary.to_csv(folder/'Final_Model_Size_Summary.csv')

configs = [
 ('Aircraft',['Sensitivity_Aircraft_Raw.csv','Sensitivity_Raw.csv','Sensitivity_Results.csv'],'Number of flights',None),
 ('Transfer',['Sensitivity_Transfer_Raw.csv'],'Planned transfer percentage',22),
 ('Gate',['Sensitivity_Gate_Paired.csv'],'Closed gate',22),
 ('Delay',['Sensitivity_Delay_Paired.csv'],'Delay time',50)]
messages = []
def log(message):
    print(message); messages.append(str(message))

for name,filenames,key,n in configs:
    try:
        path = next((folder/f for f in filenames if (folder/f).is_file()),None)
        if path is None:
            raise ValueError('Missing original results: '+', '.join(filenames))
        raw = pd.read_csv(path)
        raw.columns = raw.columns.str.strip()
        required = {key,'Seed','Number of flights','Solver status','MIP Gap','Runtime','Walking distance','Apron usage'}
        if name != 'Aircraft' or 'Actual transfer percentage' in raw:
            required.add('Actual transfer percentage')
        if name in ['Gate','Delay']:
            required.add('Walking increase')
        if not required.issubset(raw.columns):
            raise ValueError(f'{path.name}: missing columns {required-set(raw.columns)}')
        for c in required:
            raw[c] = pd.to_numeric(raw[c],errors='raise')
        if n is not None and not raw['Number of flights'].eq(n).all():
            raise ValueError('Unexpected aircraft population')
        raw = raw[(raw['Solver status']==2)&(raw['MIP Gap']<=.01)].copy()
        if raw.empty:
            raise ValueError('No accepted optimisation results')
        d = raw.merge(sizes[sizes.Analysis==name],left_on=[key,'Seed'],right_on=['Parameter','Seed'],how='outer',indicator=True,validate='one_to_one')
        unmatched = d[d['_merge']!='both']
        if not unmatched.empty:
            unmatched.to_csv(folder/f'Unmatched_{name}.csv',index=False)
            log(f'{name}: {len(unmatched)} unmatched configurations; see Unmatched_{name}.csv')
        if (d['_merge']=='left_only').any():
            raise ValueError('Original results contain unexpected configurations')
        d = d[d['_merge']=='both'].drop(columns='_merge').copy()
        if d.empty:
            raise ValueError('No matching configurations')
        if 'Actual transfer percentage' not in d:
            log(f'{name}: original transfer share unavailable; matching by parameter and seed only')
        elif not (d['Actual transfer percentage']-d.actual).abs().lt(.011).all():
            raise ValueError('Actual transfer share mismatch; check original instance generation')
        if name in ['Gate','Delay']:
            counts = d.groupby('Seed').Parameter.nunique()
            d = d[d.Seed.isin(counts[counts==len(expected[name])].index)].copy()
            if d.empty:
                raise ValueError('No complete paired seeds')
        if name=='Gate':
            d['Variable reduction'] = 100*(1-d.V/d.Seed.map(d[d.Parameter==0].set_index('Seed').V))
        if name=='Delay':
            d['C2 change'] = d.C2-d.Seed.map(d[d.Parameter==0].set_index('Seed').C2)
        d.to_csv(folder/f'Final_{name}_Merged.csv',index=False)
        cols = ['Walking distance','Apron usage','Runtime','x','y','V','C','C2','actual','MIP Gap']
        cols += [c for c in ['Walking increase','Apron change','Variable reduction','C2 change','Gate conflicts','Reassigned aircraft percentage','Affected transfer percentage'] if c in d]
        s = d.groupby('Parameter')[cols].agg(['mean','min','max'])
        s.columns = ['_'.join(c) for c in s.columns]
        s['Number of runs'] = d.groupby('Parameter').size()
        s.to_csv(folder/f'Final_{name}_Summary.csv')
        log(f'{name}: {len(d)} matched runs; max gap [%] = {100*d["MIP Gap"].max():.6f}')
        if name=='Aircraft':
            log(f'Aircraft variables/runtime correlation: {d.V.corr(d.Runtime):.4f}')
        if name=='Transfer':
            plot(d,'Parameter','Runtime','Planned transfer share [%]','Runtime [s]','Final_Transfer_Runtime')
            fig,ax = plt.subplots(figsize=(5.5,5.5))
            ax.scatter(d.y,d.Runtime,color='tab:blue',s=15,alpha=.5,label='Individual Seeds')
            ax.legend()
            ax.set_title('Computational Runtime vs. Auxiliary Variables',fontsize=9.5)
            ax.set_box_aspect(1)
            ax.set(xlabel='Number of auxiliary variables',ylabel='Runtime [s]')
            ax.grid(alpha=.3); fig.tight_layout()
            fig.savefig(folder/'Final_Transfer_Runtime_vs_Size.png',dpi=300); plt.close(fig)
            log(f'Transfer auxiliary variables/runtime correlation: {d.y.corr(d.Runtime):.4f}')
        if name=='Gate':
            negative = d[d['Walking increase'] < -1e-8].copy()
            baseline = d[d.Parameter==0].set_index('Seed')
            negative['Baseline lower bound [m]'] = negative.Seed.map(baseline['Walking distance']*(1-baseline['MIP Gap']))
            negative['Below baseline lower bound'] = negative['Walking distance'] < negative['Baseline lower bound [m]'] - 1e-6
            negative.to_csv(folder/'Final_Gate_Negative_Changes.csv',index=False)
            log(f'Gate negative objective changes: {len(negative)}; below baseline lower bound: {negative["Below baseline lower bound"].sum()}')
        if name=='Delay':
            changed = d[d.Parameter!=0]
            log(f'Delay paired C2 change/objective change correlation: {changed["C2 change"].corr(changed["Walking increase"]):.4f}')
            plot(d, 'Parameter', 'Walking increase', 'Maximum delay [min]', 'Change in walking distance [%]', 'Sensitivity_Delay_Relative')
            plot(d, 'Parameter', 'Runtime', 'Maximum delay [min]', 'Solver runtime [s]', 'Sensitivity_Delay_Runtime')
            plot(d, 'Parameter', 'Gate conflicts', 'Maximum delay [min]', 'Number of conflicting aircraft pairs', 'Sensitivity_Delay_Conflicts')
            plot(d, 'Parameter', 'Reassigned aircraft percentage', 'Maximum delay [min]', 'Reassigned aircraft [%]', 'Sensitivity_Delay_Reassignments')
    except (ValueError,KeyError,OSError) as exc:
        log(f'{name}: SKIPPED — {exc}')

(folder/'Final_Analysis_Log.txt').write_text('\n'.join(messages),encoding='utf-8')
print('Analysis finished. Check Final_Analysis_Log.txt for skipped analyses.')
