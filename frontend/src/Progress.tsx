import {t as uiText,language} from "./locale";
import React,{useEffect,useId,useState} from 'react';
import {api} from './api';
import {LoadMode,modeNames} from './types';

type Mode='sessions'|'weeks';
type TimePoint={id?:string;date:string;at?:number};
type Week={date:string;end:string;current:boolean;history_partial:boolean;workouts:number};
type WorkPoint=TimePoint&{sets:number;reps:number;seconds:number;max_seconds:number;volume_kg:number;mean_weight:number|null;max_weight:number|null;partial?:boolean};
type MusclePoint=TimePoint&{modeled_kg_reps:number|null;allocated_kg:number|null;allocated_partial:boolean;participation:number|null;effort:number|null;primary:number|null;secondary:number|null;stabilizer:number|null;partial:boolean;participation_partial:boolean;unknown_sets:number|null;unknown_workouts?:number;assessed_sets:number};
type CaloriePoint=TimePoint&{active:number|null;gross:number|null;known:number;gross_known:number;total:number;partial:boolean;gross_partial:boolean};
type ExerciseSeries={key:string;exercise_id:string;name:string;variant:string|null;load_mode:LoadMode;measurement:'time'|'reps';sessions:WorkPoint[];weeks:WorkPoint[]};
type MuscleSeries={key:string;muscle_id:string;name:string;model_version:string;map_version:string;sessions:MusclePoint[];weeks:MusclePoint[]};
type ProgressData={period:{weeks:number;start:string;end:string;timezone:string};coverage:{history_limit:number;available_workouts:number;shown_workouts:number;history_truncated:boolean;cutoff_date:string|null};
  sessions:(TimePoint&{id:string;name:string;day_name:string})[];weeks:Week[];
  body_mass:{measurements:{date:string;kg:number}[];weeks:{date:string;kg:number|null;days:number}[]};
  calories:{sessions:CaloriePoint[];weeks:CaloriePoint[]};exercises:ExerciseSeries[];muscles:MuscleSeries[];regions?:MuscleSeries[]};
type Point={key:string;date:string;at?:number;label:string;value:number|null;partial?:boolean;note:string;workoutId?:string};
const num=(n:number)=>n.toLocaleString(language,{maximumFractionDigits:2});
const date=(d:string)=>new Intl.DateTimeFormat(language,{day:'2-digit',month:'2-digit',year:'2-digit',timeZone:'UTC'}).format(new Date(d+'T12:00:00Z'));
const shortDate=(d:string)=>date(d).slice(0,5);
const energy=(n:number)=>n>0&&n<5?'<5':`≈${(Math.round(n/5)*5).toLocaleString(language)}`;

function Plot({title,points,unit,bars=false,autoScale=false,estimated=false,onOpenWorkout}:{title:string;points:Point[];unit:string;bars?:boolean;autoScale?:boolean;estimated?:boolean;onOpenWorkout:(id:string)=>void}) {
  const [chosen,setChosen]=useState<string|null>(null);
  const pattern=useId().replaceAll(':','');
  const selected=points.find(p=>p.key===chosen)||points.at(-1);
  const known=points.filter(p=>p.value!=null);
  const fmt=(v:number)=>estimated?energy(v):num(v);
  const width=540,height=240,left=55,right=18,top=18,bottom=40;
  const low=known.length?Math.min(...known.map(p=>p.value!)):0,high=known.length?Math.max(...known.map(p=>p.value!)):1;
  const min=autoScale?Math.max(0,low-Math.max((high-low)*.15,.5)):0;
  const max=Math.max(min+1,high+(high-min)*.12);
  const stamp=(p:Point)=>p.at!=null?p.at*1000:Date.parse(p.date+'T12:00:00Z');
  const first=points.length?Math.min(...points.map(stamp)):0,last=points.length?Math.max(...points.map(stamp)):1;
  const x=(p:Point)=>first===last?(width+left-right)/2:left+(stamp(p)-first)/(last-first)*(width-left-right);
  const y=(v:number)=>height-bottom-(v-min)/(max-min)*(height-top-bottom);
  const segments:Point[][]=[];
  for(const p of points){if(p.value==null){if(segments.at(-1)?.length)segments.push([]);}else{if(!segments.length)segments.push([]);segments.at(-1)!.push(p);}}
  const barWidth=Math.max(3,Math.min(26,(width-left-right)/Math.max(points.length,1)*.65));
  const ticks=[...new Set([0,Math.floor((points.length-1)/2),points.length-1])].filter(i=>i>=0&&i<points.length);
  return <div className="progress-plot" data-testid={'chart-'+title}>
    {!known.length?<div className="chart-empty" role="status">{points.length?uiText("За этот период нет числовых оценок. Пропуски не равны нулю."):uiText("Пока нет данных за выбранный период.")}</div>:<svg viewBox={`0 0 ${width} ${height}`} role="group" aria-label={title+uiText(" — график")}>
      <defs><pattern id={pattern} width="6" height="6" patternUnits="userSpaceOnUse"><path d="M-1 1L1 -1M0 6L6 0M5 7L7 5" stroke="currentColor" strokeWidth="2"/></pattern></defs>
      {[0,.5,1].map(t=>{const v=min+(max-min)*t;return <g key={t} aria-hidden="true"><line className="chart-grid" x1={left} x2={width-right} y1={y(v)} y2={y(v)}/><text className="chart-axis" x={left-8} y={y(v)+4} textAnchor="end">{num(v)}</text></g>;})}
      {!bars&&segments.filter(s=>s.length>1).map((segment,i)=><polyline key={i} className="chart-line" points={segment.map(p=>`${x(p)},${y(p.value!)}`).join(' ')} fill="none"/>)}
      {known.map(p=><g key={p.key} role="button" tabIndex={0} aria-label={`${p.label}: ${fmt(p.value!)} ${unit}${p.partial?uiText(", частичная оценка"):''}`} aria-pressed={selected?.key===p.key} onClick={()=>setChosen(p.key)} onKeyDown={e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();setChosen(p.key);}}} className="chart-point">
        {bars?<rect x={x(p)-barWidth/2} y={y(p.value!)} width={barWidth} height={Math.max(2,height-bottom-y(p.value!))} rx="2" className="chart-bar" style={{fill:p.partial?`url(#${pattern})`:undefined}}/>:<circle cx={x(p)} cy={y(p.value!)} r={selected?.key===p.key?6:4} className={p.partial?'chart-dot partial':'chart-dot'}/>}
        <circle cx={x(p)} cy={y(p.value!)} r="14" fill="transparent"/><title>{p.label}: {fmt(p.value!)} {unit}. {p.note}</title>
      </g>)}
      {ticks.map(i=><text key={i} className="chart-axis" x={x(points[i])} y={height-10} textAnchor={i===0?'start':i===points.length-1?'end':'middle'}>{shortDate(points[i].date)}</text>)}
    </svg>}
    {autoScale&&known.length>0&&<small>{uiText("Шкала массы приближена к измеренным значениям, начинается не с нуля.")}</small>}
    {points.some(p=>p.partial)&&<small className="chart-legend">{uiText("Полая точка / штриховка — неполная оценка. Разрыв — нет значения.")}</small>}
    {selected&&<div className="chart-readout" aria-live="polite"><strong>{selected.value==null?uiText("Нет оценки"):`${fmt(selected.value)} ${unit}`}{selected.partial&&selected.value!=null?uiText(" · частично"):''}</strong><span>{selected.label}</span><small>{selected.note}</small>{selected.workoutId&&<button className="text-btn" onClick={()=>onOpenWorkout(selected.workoutId!)}>{uiText("Открыть тренировку")}</button>}</div>}
    {points.length>0&&<details className="chart-data"><summary>{uiText("Данные графика (")}{points.length})</summary><div className="chart-table-wrap"><table><caption>{title}</caption><thead><tr><th>{uiText("Дата")}</th><th>{unit}</th><th>{uiText("Данные")}</th></tr></thead><tbody>{points.map(p=><tr key={p.key}><td>{p.workoutId?<button className="text-btn" onClick={()=>onOpenWorkout(p.workoutId!)}>{p.label}</button>:p.label}</td><td>{p.value==null?'—':fmt(p.value)}{p.partial?' *':''}</td><td>{p.note}</td></tr>)}</tbody></table></div></details>}
  </div>;
}

function ProgressCharts({data,mode,onOpenWorkout,onSettings}:{data:ProgressData;mode:Mode;onOpenWorkout:(id:string)=>void;onSettings:()=>void}) {
  const [exerciseKey,setExerciseKey]=useState(''),[weightMetric,setWeightMetric]=useState('mean_weight');
  const [muscleKey,setMuscleKey]=useState(''),[muscleMetric,setMuscleMetric]=useState<'effort'|'participation'|'allocated_kg'|'modeled_kg_reps'>('modeled_kg_reps');
  const [calorieMetric,setCalorieMetric]=useState<'active'|'gross'>('active');
  const exercise=data.exercises.find(e=>e.key===exerciseKey)||data.exercises.find(e=>e.load_mode!=='bodyweight')||data.exercises[0];
  const series=data.regions??data.muscles;
  const muscle=series.find(m=>m.key===muscleKey)||series[0];
  const weekly=mode==='weeks';
  const weekByDate=new Map(data.weeks.map(w=>[w.date,w]));
  const sessionById=new Map(data.sessions.map(s=>[s.id,s]));
  const label=(p:TimePoint)=>weekly?`${uiText("Неделя ")}${date(p.date)}`:`${date(p.date)}${p.at!=null?' · '+new Intl.DateTimeFormat(language,{hour:'2-digit',minute:'2-digit',timeZone:data.period.timezone}).format(p.at*1000):''}`;
  const base=(p:TimePoint):Omit<Point,'value'|'note'>=>({key:p.id||p.date,date:p.date,at:p.at,label:label(p),workoutId:weekly?undefined:p.id});
  const periodNote=(p:TimePoint)=>weekly?[weekByDate.get(p.date)?.history_partial?uiText("Видна только часть истории этой недели."):'',weekByDate.get(p.date)?.current?uiText("Текущая неделя ещё идёт."):''].filter(Boolean).join(' '):sessionById.get(p.id||'')?.name||'';
  const massPoints:Point[]=weekly?data.body_mass.weeks.map(p=>({...base(p),value:p.kg,note:`${uiText("Дней с измерениями: ")}${p.days}. ${weekByDate.get(p.date)?.current?uiText("Текущая неделя ещё идёт."):''}`})):
    data.body_mass.measurements.map(p=>({key:p.date,date:p.date,label:date(p.date),value:p.kg,note:uiText("Последнее уточнение за эту дату.")}));
  const metricOptions:Record<string,string>=exercise?.measurement==='time'?{max_seconds:uiText("Самое долгое удержание"),seconds:uiText("Суммарное время удержаний")}:exercise?.load_mode==='bodyweight'?{reps:uiText("Всего повторений")}:{mean_weight:uiText("Средний вес гантели"),max_weight:uiText("Максимальный вес гантели"),volume_kg:uiText("Поднятый вес за все повторения"),reps:uiText("Всего повторений")};
  const metric=weightMetric in metricOptions?weightMetric:Object.keys(metricOptions)[0];
  const weightUnit=metric.includes('seconds')?uiText("с"):metric==='reps'?uiText("повт."):metric==='volume_kg'?uiText("кг объёма"):uiText("кг / гантель");
  const weightSource=exercise?.[mode]||[];
  const weightPoints:Point[]=(weekly?data.weeks:weightSource).map(p=>{const value=weekly?weightSource.find(v=>v.date===p.date):p as WorkPoint;return {...base(p),value:value?(value[metric as keyof WorkPoint] as number|null):null,partial:!!value?.partial,
    note:value?`${value.sets}${uiText(" подходов · ")}${value.reps}${uiText(" повторений · ")}${value.seconds}${uiText(" с · ")}${num(value.volume_kg)}${uiText(" кг внешнего объёма. ")}${periodNote(p)}`:`${uiText("Нет записанных подходов этого варианта. ")}${periodNote(p)}`};});
  const musclePoints:Point[]=(muscle?.[mode]||[]).map(p=>({...base(p),value:p[muscleMetric],partial:(muscleMetric==='allocated_kg'||muscleMetric==='modeled_kg_reps')?p.allocated_partial:muscleMetric==='effort'?p.partial:p.participation_partial,
    note:`${uiText("Оценено подходов: ")}${p.assessed_sets}${uiText("; без оценки: ")}${p.unknown_sets??uiText("неизвестно")}${p.unknown_workouts?`${uiText("; ещё тренировок без сопоставимой карты: ")}${p.unknown_workouts}`:''}. ${muscleMetric==='effort'&&p.effort!=null?`${uiText("Основная работа ")}${num(p.primary||0)}${uiText(", помощь ")}${num(p.secondary||0)}${uiText(", стабилизация ")}${num(p.stabilizer||0)}.`:''} ${periodNote(p)}`}));
  const caloriePoints:Point[]=data.calories[mode].map(p=>({...base(p),value:p[calorieMetric],partial:calorieMetric==='active'?p.partial:p.gross_partial,
    note:`${uiText("Оценено тренировок: ")}${calorieMetric==='active'?p.known:p.gross_known}${uiText(" из ")}${p.total}. ${periodNote(p)}`}));
  const scales=[...new Set(series.map(m=>m.model_version+'/'+m.map_version))];
  return <div className="progress-cards">
    <section className="progress-card" aria-label={uiText("Прогресс массы тела")}><div className="section-heading"><h2>{uiText("Масса тела")}</h2><span className="chart-unit">{uiText("КГ")}</span></div><p className="hint">{weekly?uiText("Среднее по дням с измерениями. Каждый день учитывается один раз."):uiText("Измерения по датам. Если за день было уточнение, используем последнее.")}{uiText(" Пропущенные дни не заполняются.")}</p>
      <Plot title={uiText("Масса тела")} points={massPoints} unit={uiText("кг")} autoScale onOpenWorkout={onOpenWorkout}/><button className="text-btn" onClick={onSettings}>{uiText("Добавить измерение в настройках →")}</button>
    </section>
    <section className="progress-card" aria-label={uiText("Прогресс рабочих весов")}><div className="section-heading"><h2>{uiText("Рабочие веса")}</h2><span className="chart-unit">{uiText("ФАКТ")}</span></div>
      {exercise?<><label>{uiText("Упражнение и режим")}<select value={exercise.key} onChange={e=>setExerciseKey(e.target.value)}>{data.exercises.map(e=><option key={e.key} value={e.key}>{e.name} · {modeNames[e.load_mode]}{!e.variant?uiText(" · прежний вариант"):''}</option>)}</select></label><p className="hint">{exercise.variant||uiText("Точный вариант не записан в старой тренировке; он показан отдельно.")}</p><label>{uiText("Показатель упражнения")}<select value={metric} onChange={e=>setWeightMetric(e.target.value)}>{Object.entries(metricOptions).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
      <Plot title={uiText("Рабочие веса")} points={weightPoints} unit={weightUnit} onOpenWorkout={onOpenWorkout}/>
      <p className="hint">{uiText("Средний вес одной гантели взвешен по повторениям, включая все записанные подходы. За неделю считаем по всем повторениям, а не усредняем средние тренировок. Разные режимы и варианты сравниваются отдельно. Изменение веса само по себе не означает прирост силы при других повторениях или технике.")}</p></>:<div className="chart-empty">{uiText("После завершения тренировок здесь появятся фактические веса, повторения или время удержания.")}</div>}
    </section>
    <section className="progress-card" aria-label={uiText("Прогресс нагрузки по мышцам")}><div className="section-heading"><h2>{uiText("Нагрузка по мышцам")}</h2><span className="chart-unit">{uiText(muscleMetric==="modeled_kg_reps"?"кг·повт.":muscleMetric==="allocated_kg"?"КГ":"БАЛЛЫ")}</span></div>
      {muscle?<><label>{uiText("Мышечная группа")}<select value={muscle.key} onChange={e=>setMuscleKey(e.target.value)}>{series.map(m=><option key={m.key} value={m.key}>{m.name}{scales.length>1?`${uiText(" · шкала ")}${scales.indexOf(m.model_version+'/'+m.map_version)+1}`:''}</option>)}</select></label><label>{uiText("Показатель нагрузки")}<select value={muscleMetric} onChange={e=>setMuscleMetric(e.target.value as 'effort'|'participation'|'allocated_kg'|'modeled_kg_reps')}><option value="modeled_kg_reps">{uiText("Расчётный объём")}</option><option value="allocated_kg">{uiText("Доля объёма гантелей")}</option><option value="effort">{uiText("С учётом усилия")}</option><option value="participation">{uiText("Базовое участие")}</option></select></label>
      <Plot title={uiText("Нагрузка по мышцам")} points={musclePoints} unit={uiText(muscleMetric==="modeled_kg_reps"?"кг·повт.":muscleMetric==="allocated_kg"?"кг":"балл.")} bars onOpenWorkout={onOpenWorkout}/>
      <p className="hint">{weekly?uiText("Сумма за неделю. "):uiText("Значение за тренировку. ")}{uiText("Берём сохранённую оценку, не пересчитываем старые записи по текущему профилю. Неизвестное усилие не равно нулю; частичная сумма включает только оценённую часть. Баллы условные, не проценты усталости или роста мышц.")}</p>{scales.length>1&&<p className="notice">{uiText("В истории есть разные шкалы оценки. Их значения не складываются; выбери нужную шкалу в списке мышц.")}</p>}</>:<div className="chart-empty">{uiText("Нужны завершённые тренировки с сохранённой картой мышц. Старым записям оценки не приписываются.")}</div>}
    </section>
    <section className="progress-card" aria-label={uiText("Прогресс калорий")}><div className="section-heading"><h2>{uiText("Калории")}</h2><span className="chart-unit">{uiText("ОЦЕНКА")}</span></div><label>{uiText("Какие калории")}<select value={calorieMetric} onChange={e=>setCalorieMetric(e.target.value as 'active'|'gross')}><option value="active">{uiText("Активные, сверх покоя")}</option><option value="gross">{uiText("Общие, включая покой")}</option></select></label>
      <Plot title={uiText("Калории")} points={caloriePoints} unit={uiText("ккал")} bars estimated onOpenWorkout={onOpenWorkout}/><p className="hint">{weekly?uiText("Сумма сохранённых оценок за неделю. "):uiText("Сохранённая оценка каждой тренировки. ")}{uiText("Без массы тела, подходящей категории или длительности значение отсутствует. Неделя без завершённых тренировок в доступной истории — 0; неделя с неизвестными калориями — пропуск или частичная сумма. Текущую неделю нельзя напрямую сравнивать с полной.")}</p>
    </section>
  </div>;
}

export function Progress({onOpenWorkout,onSettings}:{onOpenWorkout:(id:string)=>void;onSettings:()=>void}) {
  const [weeks,setWeeks]=useState(12),[mode,setMode]=useState<Mode>('sessions'),[retry,setRetry]=useState(0);
  const [state,setState]=useState<{weeks:number;data:ProgressData}|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState('');
  useEffect(()=>{let live=true;setLoading(true);setError('');void api<ProgressData>(`/statistics/progress?weeks=${weeks}`).then(data=>{if(live)setState({weeks,data});}).catch(()=>{if(live)setError(uiText("Не удалось загрузить графики. Проверь соединение и повтори."));}).finally(()=>{if(live)setLoading(false);});return()=>{live=false;};},[weeks,retry]);
  useEffect(()=>{const visible=()=>{if(document.visibilityState==='visible')setRetry(n=>n+1);};document.addEventListener('visibilitychange',visible);return()=>document.removeEventListener('visibilitychange',visible);},[]);
  const data=state?.weeks===weeks?state.data:null;
  return <section className="progress-page" aria-label={uiText("Прогресс")}><div className="eyebrow">{uiText("ИЗМЕНЕНИЯ ВО ВРЕМЕНИ")}</div><h1>{uiText("Твой")}<br/><em>{uiText("прогресс.")}</em></h1><label>{uiText("Период графиков")}<select value={weeks} onChange={e=>setWeeks(Number(e.target.value))}>{[4,12,26,52].map(n=><option key={n} value={n}>{n} {n===4?uiText("недели"):uiText("недель")}</option>)}</select></label><div className="chips" aria-label={uiText("Группировка графиков")}><button aria-pressed={mode==='sessions'} className={mode==='sessions'?'active':''} onClick={()=>setMode('sessions')}>{uiText("По тренировкам")}</button><button aria-pressed={mode==='weeks'} className={mode==='weeks'?'active':''} onClick={()=>setMode('weeks')}>{uiText("По неделям")}</button></div>
    <p className="hint">{uiText("Масса тела — по измерениям; остальные показатели — по завершённым тренировкам. Неделя начинается в понедельник.")}</p>
    {error?<div role="alert" className="notice">{error}<button className="text-btn" onClick={()=>setRetry(n=>n+1)}>{uiText("Повторить загрузку графиков")}</button></div>:loading||!data?<p role="status">{uiText("Загружаем прогресс…")}</p>:<>
      <p className="hint" data-testid="progress-coverage">{date(data.period.start)} — {date(data.period.end)} · {data.period.timezone}{uiText(". Тренировок за период: ")}{data.coverage.shown_workouts}{uiText(". Бесплатная история — последние ")}{data.coverage.history_limit}.</p>
      {data.coverage.history_truncated&&<p className="notice">{uiText("Часть прежней истории за пределами последних ")}{data.coverage.history_limit}{uiText(" тренировок. Недельные суммы используют то же окно; неполные недели отмечены. История измерений массы тела считается отдельно.")}</p>}
      {!data.sessions.length&&<p className="hint">{uiText("За этот период нет доступных завершённых тренировок. График массы тела доступен независимо от них.")}</p>}
    </>}
    {state&&<div hidden={!!error||loading||!data}><ProgressCharts data={state.data} mode={mode} onOpenWorkout={onOpenWorkout} onSettings={onSettings}/></div>}
  </section>;
}
