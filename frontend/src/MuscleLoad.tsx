import {t as uiText,language} from "./locale";
import React,{useEffect,useState} from 'react';
import {regionOf} from './regions';
import {api} from './api';
import {CompletedExercise,Exercise,LoadSummary,MuscleProfile,Program} from './types';
import {CalorieCard,effortName} from './Energy';

const points=(value:number)=>value.toLocaleString(language,{maximumFractionDigits:2});
const roles={primary:uiText("Основная работа"),secondary:uiText("Помогают"),stabilizer:uiText("Стабилизируют")};

export function ExerciseMuscles({profile}:{profile:MuscleProfile|null}) {
  if(!profile)return <p className="hint">{uiText("Архивное упражнение: оценка участия мышц не задана.")}</p>;
  const grouped=new Map<string,string>();
  for(const role of Object.keys(roles))for(const c of profile.contributions){
    const region=regionOf[c.muscle_id];
    if(c.role===role&&region&&!grouped.has(region))grouped.set(region,role);
  }
  return <section className="exercise-muscles"><h3>{uiText("Какие мышцы участвуют")}</h3><p className="hint">{profile.variant}</p>
    {Object.entries(roles).map(([role,label])=>{const names=[...grouped].filter(([,r])=>r===role).map(([name])=>uiText(name));return names.length?<p key={role}><strong>{label} · </strong>{names.join(', ')}</p>:null;})}
    <details><summary>{uiText("Анатомические подробности")}</summary>{Object.entries(roles).map(([role,label])=><p key={role}><strong>{label}: </strong>{profile.contributions.filter(c=>c.role===role).map(c=>`${c.name} (${points(c.coefficient)})`).join(', ')||uiText("Отдельно не выделены")}</p>)}
    <p className="hint">{profile.notes}</p><small>{uiText("Условные баллы за один подход. Роли — упрощённая анатомическая модель, коэффициенты не измерены экспериментально.")}</small>
    </details><details><summary>{uiText("Источники карты")}</summary><ul>{profile.sources.map((url,i)=><li key={url}><a href={url} target="_blank" rel="noopener noreferrer">{uiText("Источник ")}{i+1} · {new URL(url).hostname}</a></li>)}</ul></details></section>;
}

export function MuscleLoad({program,dayIndex,exercises}:{program:Program;dayIndex:number;exercises:Exercise[]}) {
  const [scope,setScope]=useState<'day'|'all'>('day');
  const [result,setResult]=useState<{signature:string;data:LoadSummary}|null>(null),[failure,setFailure]=useState('');
  const days=scope==='all'?program.days:[program.days[dayIndex]];
  const entries=days.filter(Boolean).flatMap(day=>day.exercises.map((e,index)=>{
    const c=day.circuit;
    const planned=c?Array.from({length:c.rounds},(_,round)=>({...e.sets[0],rest:index+1<day.exercises.length?c.exercise_rest:round+1<c.rounds?c.round_rest:0})):e.sets;
    return {exercise_id:e.exercise_id,sets:planned.length,load_mode:e.load_mode,planned_sets:planned};
  }));
  const signature=JSON.stringify({exercises:entries,energy_days:days.filter(d=>d?.exercises.length).map(d=>({name:d.name,activity:d.activity||'unknown',estimated_minutes:d.estimated_minutes||null}))});
  const current=result?.signature===signature?result.data:null;
  useEffect(()=>{
    let live=true;setFailure('');
    const timer=setTimeout(()=>{void api<LoadSummary>('/muscle-load/preview','POST',JSON.parse(signature)).then(data=>{if(live)setResult({signature,data});}).catch(()=>{if(live)setFailure(uiText("Не удалось обновить оценку. Проверьте значения и соединение."));});},250);
    return()=>{live=false;clearTimeout(timer);};
  },[signature]);
  return <section className="muscle-summary" aria-label={uiText("Нагрузка по мышцам")}>
    <div className="section-heading"><h2>{uiText("Нагрузка по мышцам")}</h2><span className="badge">{uiText("ПРОБНАЯ")}</span></div>
    <p className="hint">{uiText("План: объём работы и условные баллы участия и усилия.")}</p>
    {program.days.length>1&&<div className="chips"><button type="button" className={scope==='day'?'active':''} onClick={()=>setScope('day')}>{uiText("Этот день")}</button><button type="button" className={scope==='all'?'active':''} onClick={()=>setScope('all')}>{uiText("Вся программа")}</button></div>}
    <p className="muscle-scope">{scope==='all'?uiText("Сумма по всем дням"):program.days[dayIndex]?.name||uiText("Текущий день")}</p>
    {failure?<p role="status" className="hint">{failure}</p>:!current?<p role="status" className="hint">{uiText("Считаем участие мышц…")}</p>:<><MuscleResult result={current} exercises={exercises}/>{current.energy_days?.map((d,i)=><div key={i}><p className="hint">{d.name}</p><CalorieCard value={d.calories} forecast/></div>)}</>}
  </section>;
}

export function ExerciseSeries({exercises=[]}:{exercises?:CompletedExercise[]}) {
  if (!exercises.length) return null;
  return <section aria-label={uiText("Упражнения")}>
    <h2>{uiText("Упражнения")}</h2>
    {exercises.map(({exercise_id,name,measurement,sets})=><p key={exercise_id+measurement}>
      {name} — {sets.reduce((sum,value)=>sum+value,0)}{measurement==='time'?' '+uiText("с"):''}{sets.length>1?' = '+sets.join(' + '):''}
    </p>)}
  </section>;
}

export function MuscleResult({result:current,exercises=[]}:{result:LoadSummary;exercises?:Exercise[]}) {
  const [all,setAll]=useState(false);
  const [anatomy,setAnatomy]=useState(false);
  const rows=anatomy?current.muscles:current.regions??[];
  const volume=(row:LoadSummary['muscles'][number])=>row.modeled_kg_reps??row.allocated_kg??0;
  const hasVolume=rows.some(row=>volume(row)>0);
  const ranked=hasVolume?[...rows].sort((a,b)=>volume(b)-volume(a)):rows;
  const barValue=(row:LoadSummary['muscles'][number])=>hasVolume?volume(row):row.score;
  const max=ranked.length?barValue(ranked[0])||1:1;
  const sourceNames:Record<string,string>={planned:uiText("задано в плане"),history:uiText("сопоставимый личный результат"),plank_reference:uiText("ориентир планки"),unknown:uiText("без оценки"),breathing:uiText("ограничено дыханием"),self_report:uiText("самооценка после подхода")};
  return <><p className="hint" data-testid="muscle-coverage">{uiText("Учтено упражнений: ")}{current.coverage.mapped_exercises}{uiText(" из ")}{current.coverage.total_exercises}{uiText(" · подходов: ")}{current.coverage.mapped_sets}{uiText(" из ")}{current.coverage.total_sets}</p>
    <p className="hint" data-testid="effort-coverage">{uiText("Усилие оценено: ")}{current.coverage.assessed_sets}{uiText(" из ")}{current.coverage.total_sets}{uiText(" подходов. Неоценённые не равны нулевой нагрузке.")}</p>
    {current.unmapped_exercise_ids.length>0&&<p className="notice" data-testid="muscle-unmapped">{uiText("Неполная оценка. Ещё не учтены: ")}{current.unmapped_exercise_ids.map(id=>exercises.find(e=>e.id===id)?.name||id).join(', ')}.</p>}
    {!current.coverage.total_exercises?<p className="hint">{uiText("Добавь упражнения, чтобы увидеть их суммарный вклад.")}</p>:!current.muscles.length?<p className="hint">{uiText("В комплексе пока нет подходов упражнений с картой мышц.")}</p>:<>
      {(all||!anatomy?ranked:ranked.slice(0,6)).map(row=>!anatomy&&!current.planned&&row.modeled_kg_reps!==undefined
        ? <div className="muscle-row" key={row.muscle_id} data-testid={'muscle-'+row.muscle_id}>
            <div className="muscle-row-heading"><strong>{row.name}</strong><span>{points(row.modeled_kg_reps)} {uiText("кг·повт.")}</span></div>
            <div className="muscle-bar" aria-hidden="true"><i style={{width:`${hasVolume?volume(row)/max*100:0}%`}}/></div>
          </div>
        : <div className="muscle-row" key={row.muscle_id} data-testid={'muscle-'+row.muscle_id}>
        <div className="muscle-row-heading"><strong>{row.name}</strong><span>{uiText("Участие: ")}<span data-testid="muscle-score">{points(row.score)}</span></span></div>
        {row.modeled_kg_reps!==undefined?<p>{uiText("Расчётный объём")} <strong>{points(row.modeled_kg_reps)} {uiText("кг·повт.")}</strong></p>:row.allocated_kg!==undefined&&<p>{uiText("Доля объёма гантелей")} <strong>{row.allocated_kg.toLocaleString(language)} {uiText("кг")}</strong>
          {!!row.hold_seconds&&<> · {uiText("Удержание")} {row.hold_seconds} {uiText("с")}</>}
          {!!row.bodyweight_reps&&<> · {uiText("Со своим весом")} {row.bodyweight_reps} {uiText("повт.")}</>}</p>}
        <div className="muscle-bar" aria-hidden="true"><i style={{width:`${barValue(row)/max*100}%`}}/></div>
        <p className="effort-result">{uiText("Усилие: ")}<strong data-testid="effort-score">{row.effort_score==null?uiText("не оценено"):points(row.effort_score)}</strong>{row.unknown_sets>0&&`${uiText(" · ещё ")}${row.unknown_sets}${uiText(" подходов без оценки")}`}</p>
        {row.effort_score!=null&&<small>{uiText("Баллы усилия: основная работа ")}{points(row.primary_effort)}{uiText(" · помощь ")}{points(row.secondary_effort)}{uiText(" · стабилизация ")}{points(row.stabilizer_effort)}</small>}
        {anatomy&&<small>{[row.primary_sets?`${uiText("Основная работа: ")}${row.primary_sets}`:'',row.secondary_sets?`${uiText("Помощь: ")}${row.secondary_sets}`:'',row.stabilizer_sets?`${uiText("Стабилизация: ")}${row.stabilizer_sets}`:''].filter(Boolean).join(' · ')}{uiText(" подходов")}</small>}
      </div>)}
      <button type="button" className="text-btn" onClick={()=>setAnatomy(!anatomy)}>{anatomy?uiText("По группам мышц"):uiText("Анатомические подробности")}</button>
      {anatomy&&current.muscles.length>6&&<button type="button" className="text-btn" onClick={()=>setAll(!all)}>{all?uiText("Свернуть список"):`${uiText("Все мышцы (")}${current.muscles.length})`}</button>}
    </>}
    {!!current.movement_totals?.body&&<p className="hint">{uiText("В объём групп входят гантели и расчётная доля массы тела в приседаниях.")}</p>}
    {anatomy&&!!current.squat_sets?.length&&<details><summary>{uiText("Приседания с учётом массы тела")}</summary>
      <p>{uiText("Сравнение подходов при одинаковой глубине: 88% массы тела плюс гантели. Индекс квадрицепсов рассчитан по условной доле карты упражнения.")}</p>
      {current.squat_sets.map((s,i)=><p key={i}>{uiText("Подход ")}{s.set_number} · {s.reps} × {s.weight} {uiText("кг на гантель")} · {uiText("Индекс квадрицепсов")} ≈ {points(s.quads)} {uiText("кг·повт.")}</p>)}
      <a href={current.squat_source} target="_blank" rel="noopener noreferrer">{uiText("Источник")}</a></details>}
    <details className="workload-details"><summary>{uiText("Объём и оценки по упражнениям")}</summary>{current.workloads.map(w=><div className="workload-row" key={w.exercise_id+w.load_mode}><strong>{w.name}</strong><p>{w.sets}{uiText(" подходов · ")}{w.seconds?`${w.seconds}${uiText(" с")}`:`${w.reps}${uiText(" повторений")}`} · {w.volume_kg}{uiText(" кг внешнего объёма")}</p>{w.assessments.map((a,i)=><small key={i}>{uiText("Подход ")}{a.set_number}: {a.seconds?`${a.seconds}${uiText(" с")}`:`${a.reps} × ${a.weight}${uiText(" кг")}`} · {effortName(a.effort,!!a.seconds)} · {sourceNames[a.source]||a.source}</small>)}</div>)}</details>
    <details className="muscle-explanation"><summary>{uiText("Как считается оценка")}</summary><p>{uiText("Участие за подход: основная мышца — 1, помогающая — 0,5, стабилизатор — 0,25. Баллы усилия — участие × трудность: легко 0,5; умеренно 0,75; тяжело 1. Это условные коэффициенты, не измеренные проценты усталости, активации или роста мышц. Не требуется выполнять подход до отказа.")}</p><p>{uiText("Объём гантелей делится между мышцами пропорционально коэффициентам карты упражнения. Это оценка вклада во внешний объём. Время удержания и повторения со своим весом показаны отдельно.")}</p><p>{uiText("Вес и повторения учитываются в объёме каждого подхода, время удержания — отдельно. Килограммы не переводятся в мышечные баллы. Прогноз берётся из заданного усилия, точного совпадения веса, числа повторений/секунд, режима и номера подхода за последние 30 дней при той же известной массе тела, либо личного ориентира планки. Изменение параметров отменяет неподходящий прогноз. После выполнения применяется только самооценка фактического подхода.")}</p><p>{uiText("Ориентир планки задаётся в настройках: менее 50% времени — легко, 50–79% — умеренно, 80–100% — тяжело. Выше ориентира прогноз неизвестен. Это приближение; лучший результат не считается пределом автоматически. Для бёрпи и скалолаза остановка из-за дыхания не даёт оценки локального усилия мышц.")}</p><p>{uiText("Один подход с двумя гантелями или на обе стороны учитывается один раз в карте; режим сторон влияет на повторения и внешний объём. Роли мышц упрощены, усилие всего движения не равно усилию каждой мышцы.")}</p></details>
  </>;
}
