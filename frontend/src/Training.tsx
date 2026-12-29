import {t as uiText,language} from "./locale";
import React,{useEffect,useState} from 'react';
import {get,set} from 'idb-keyval';
import {duration} from './api';
import {EffortSelect} from './Energy';
import {Media} from './ExerciseMedia';
import {Command,Day,Exercise,Pending,PlannedSet,Program,Step,Workout} from './types';

const plural=(n:number,one:string,few:string,many:string)=>`${n} ${n%100>=11&&n%100<=14?many:n%10===1?one:n%10>=2&&n%10<=4?few:many}`;
const validValues=(step:Step,v:PlannedSet)=>{
  const weight=Number(v.weight);
  return (step.measurement==='time'||Number.isInteger(v.reps)&&v.reps>=1&&v.reps<=1000)&&Number.isFinite(weight)&&weight>=0&&weight<=1000&&Math.abs(weight*100-Math.round(weight*100))<.00001;
};

export function trainingMinutes(day:Day) {
  if(day.estimated_minutes)return Math.round(Number(day.estimated_minutes));
  const sets=day.exercises.flatMap(e=>e.sets);
  return Math.max(1,Math.round(sets.reduce((n,s,i)=>n+Math.max(s.seconds,s.reps*3)+5+(i<sets.length-1?s.rest:0),0)/60));
}

export function TrainingCard({program,day,index,onOpen}:{program:Program;day:Day;index:number;onOpen:()=>void}) {
  return <button className={'training-card tone-'+index%3} onClick={onOpen}>
    <span className="training-card-top"><span className="training-kind">{program.builtin?program.equipment_label:uiText("Моя тренировка")}</span><span aria-hidden="true">↗</span></span>
    <strong>{program.days.length===1?program.name:day.name}</strong>
    {program.days.length>1&&<span className="training-caption">{program.name}</span>}
    {program.description&&<span className="training-caption">{program.description}</span>}
    <span className="training-meta">≈ {trainingMinutes(day)}{uiText(" мин ")}<i/> {plural(day.exercises.length,uiText("упражнение"),uiText("упражнения"),uiText("упражнений"))} <i/> {plural(day.exercises.reduce((n,e)=>n+e.sets.length,0),uiText("подход"),uiText("подхода"),uiText("подходов"))}</span>
  </button>;
}

export function TrainingPreview({program,day,exercises,busy,hasActive,onStart,onResume,onBack,onTechnique}:{program:Program;day:Day;exercises:Exercise[];busy:boolean;hasActive:boolean;onStart:()=>void;onResume:()=>void;onBack:()=>void;onTechnique:(ex:Exercise)=>void}) {
  return <><button className="text-btn back-link" onClick={onBack}>{uiText("← Тренировки")}</button><span className="eyebrow">{program.builtin?uiText("ГОТОВАЯ ТРЕНИРОВКА"):uiText("МОЯ ТРЕНИРОВКА")}</span>
    <h1>{program.days.length===1?program.name:day.name}</h1><p className="lede">{program.description||program.name}</p>
    <div className="preview-facts"><span>≈ {trainingMinutes(day)}{uiText(" минут")}</span><span>{plural(day.exercises.length,uiText("упражнение"),uiText("упражнения"),uiText("упражнений"))}</span><span>{plural(day.exercises.reduce((n,e)=>n+e.sets.length,0),uiText("подход"),uiText("подхода"),uiText("подходов"))}</span></div>
    <button className="wide primary-action" disabled={busy} onClick={hasActive?onResume:onStart}>{hasActive?uiText("Продолжить начатую тренировку"):uiText("Начать тренировку")} <span aria-hidden="true">→</span></button>
    {hasActive&&<p className="hint">{uiText("Сначала закончи текущую тренировку.")}</p>}
    <section className="training-outline" aria-label={uiText("План тренировки")}><h2>{uiText("Что будем делать")}</h2>{day.exercises.map((entry,i)=>{
      const ex=exercises.find(e=>e.id===entry.exercise_id);const first=entry.sets[0];
      return <div className="outline-row" key={entry.id}><span className="outline-index">{String(i+1).padStart(2,'0')}</span><div className="grow"><strong>{ex?.name||uiText("Упражнение")}</strong><small>{entry.sets.length}{uiText(" подхода · ")}{ex?.measurement==='time'?`${first.seconds}${uiText(" с")}`:`${first.reps}${uiText(" повторов")}`}{entry.load_mode==='per_side'?uiText(" на сторону"):''}{uiText(" · отдых ")}{first.rest}{uiText(" с")}</small></div>{ex&&<button className="icon-btn" aria-label={uiText("Техника: ")+ex.name} onClick={()=>onTechnique(ex)}>ⓘ</button>}</div>;
    })}</section><p className="hint">{uiText("Пять секунд на подготовку перед каждым подходом. Завершение — по твоему нажатию.")}</p>
  </>;
}

// A queued stop immediately freezes the local timer while retaining the exact
// button timestamp for the server. Only one durable command is pending at once.
export function pendingWorkout(workout:Workout,pending:Pending|null):Workout {
  if(!pending||pending.workout_id!==workout.id||pending.command.version!==workout.version)return workout;
  const cmd=pending.command,stamp=cmd.occurred_at;if(stamp===undefined)return workout;
  if(cmd.kind==='bout_start')return {...workout,bout:{step_id:workout.steps[workout.cursor].id,started_at:stamp+5,paused_seconds:0}};
  if(cmd.kind==='bout_finish'&&workout.bout){
    const step=workout.steps[workout.cursor],elapsed=Math.max(0,stamp-workout.bout.started_at-workout.bout.paused_seconds);
    const steps=workout.steps.map(s=>s.id===step.id?{...s,actual:{reps:cmd.reps||0,seconds:s.measurement==='time'?Math.round(elapsed):0,weight:cmd.weight||'0',completed_at:stamp,duration_seconds:elapsed,effort:cmd.effort}}:s);
    const rest=workout.cursor+1<steps.length?step.planned.rest:0;
    return {...workout,steps,cursor:workout.cursor+1,bout:null,rest_end_at:rest?stamp+rest:null,rest_started_at:rest?stamp:null,work_seconds:(workout.work_seconds||0)+elapsed};
  }
  return workout;
}

function Values({step,values,onChange}:{step:Step;values:PlannedSet;onChange:(v:PlannedSet)=>void}) {
  return <><div className="measure-form compact-inputs">{step.measurement==='reps'&&<label>{step.load_mode==='per_side'?uiText("Повторы на сторону"):uiText("Повторения")}<input aria-label={uiText("Фактические повторения")} type="number" inputMode="numeric" min="1" max="1000" value={values.reps} onChange={e=>onChange({...values,reps:Number(e.target.value)})}/></label>}
    {step.load_mode!=='bodyweight'&&<label>{uiText("Одна гантель, кг")}<input aria-label={uiText("Фактический вес")} type="number" inputMode="decimal" min="0" max="1000" step=".25" value={values.weight} onChange={e=>onChange({...values,weight:e.target.value})}/></label>}</div><EffortSelect value={values.effort||'unknown'} timed={step.measurement==='time'} onChange={effort=>onChange({...values,effort})}/></>;
}

function LastSet({step,disabled,onSave}:{step:Step;disabled:boolean;onSave:(v:Partial<Command>)=>void}) {
  const [values,setValues]=useState<PlannedSet>({...step.planned,...step.actual,effort:step.actual?.effort||'unknown'});
  const [saved,setSaved]=useState(false);
  useEffect(()=>{setValues({...step.planned,...step.actual,effort:step.actual?.effort||'unknown'});},[step.actual?.reps,step.actual?.weight,step.actual?.effort]);
  return <details className="last-set"><summary>{uiText("Последний подход · уточнить результат")}</summary><p>{step.name}{uiText(" · подход ")}{step.set_number}</p><Values step={step} values={values} onChange={v=>{setValues(v);setSaved(false);}}/>
    {step.actual?.duration_seconds!==undefined&&<p className="hint">{uiText("Выполнение: ")}{duration(step.actual.duration_seconds)}</p>}
    <button className="secondary wide" disabled={disabled||!validValues(step,values)} onClick={()=>{onSave({reps:values.reps,weight:values.weight,effort:values.effort,step_id:step.id});setSaved(true);}}>{saved?uiText("Сохранить ещё раз"):uiText("Сохранить уточнение")}</button></details>;
}

function CurrentSet({workout,step,exercise,clock,disabled,online,storageKey,onAction,onTechnique}:{workout:Workout;step:Step;exercise?:Exercise;clock:number;disabled:boolean;online:boolean;storageKey:string;onAction:(kind:string,v?:Partial<Command>)=>void;onTechnique:()=>void}) {
  const [values,setValues]=useState<PlannedSet>({...step.planned,effort:'unknown'}),[ready,setReady]=useState(false);
  useEffect(()=>{let live=true;get<PlannedSet>(storageKey).then(v=>{if(live){if(v)setValues(v);setReady(true);}}).catch(()=>setReady(true));return()=>{live=false;};},[storageKey]);
  useEffect(()=>{if(ready)void set(storageKey,values).catch(()=>{});},[values,ready,storageKey]);
  const bout=workout.bout,countdown=bout?Math.max(0,Math.ceil(bout.started_at-clock)):0;
  const elapsed=bout?Math.max(0,clock-bout.started_at-bout.paused_seconds):0;
  const valid=validValues(step,values);
  return <section className="current-set" aria-label={uiText("Текущее упражнение")}>
    <div className="session-stage">{countdown?uiText("ПРИГОТОВЬСЯ"):bout?uiText("ВЫПОЛНЯЕТСЯ"):uiText("ТВОЙ СЛЕДУЮЩИЙ ПОДХОД")}<span>{uiText("Подход ")}{step.set_number} / {step.set_count}</span></div>
    <h1>{step.name}</h1><div className="target-line"><strong>{step.measurement==='time'?`${step.planned.seconds}${uiText(" с")}`:`${values.reps}${uiText(" повторов")}`}</strong>{step.load_mode==='per_side'&&<span>{uiText("на каждую сторону")}</span>}{step.load_mode!=='bodyweight'&&<span>{Number(values.weight)>0?`${values.weight}${uiText(" кг / гантель")}`:uiText("Вес пока не указан")}</span>}</div>
    <button className="text-btn technique-button" onClick={onTechnique}>{uiText("ⓘ Техника выполнения")}</button>
    {countdown?<><div className="preparation-count" role="timer" aria-label={uiText("Подготовка")}>{countdown}</div><p>{uiText("Займи исходное положение")}</p><button className="secondary wide" disabled={disabled} onClick={()=>onAction('bout_cancel')}>{uiText("Отменить подготовку")}</button></>:bout?<><div className="elapsed-line">{uiText("Время выполнения ")}<strong role="timer" data-testid="exercise-elapsed">{duration(elapsed)}</strong></div><button className="wide primary-action finish-action" disabled={disabled||elapsed<1||!valid} onClick={()=>onAction('bout_finish',values)}>{uiText("Закончить подход ")}<span aria-hidden="true">✓</span></button></>:<><button className="wide primary-action" disabled={disabled||!ready||!online||!valid} onClick={()=>onAction('bout_start')}>{step.set_number===1?uiText("Начать упражнение"):uiText("Начать подход")} <span aria-hidden="true">→</span></button><p className="hint">{online?uiText("После нажатия — 5 секунд на подготовку"):uiText("Для начала подхода нужно соединение")}</p></>}
    <Media exercise={exercise} large/>
    {!countdown&&<details className="set-options"><summary>{uiText("Повторы, вес и усилие")}</summary><Values step={step} values={values} onChange={setValues}/><p className="hint">{uiText("Можно уточнить сейчас или во время следующего отдыха. Время выполнения фиксируется автоматически.")}</p></details>}
  </section>;
}

export function TrainingSession({workout:w,exercises,clock,disabled,online,userId,timezone,onAction,onTechnique,onHome,onFinish}:{workout:Workout;exercises:Exercise[];clock:number;disabled:boolean;online:boolean;userId:string;timezone:string;onAction:(kind:string,v?:Partial<Command>)=>void;onTechnique:(id:string)=>void;onHome:()=>void;onFinish:()=>void}) {
  const step=w.steps[w.cursor],rest=w.rest_end_at&&w.rest_end_at>clock,paused=w.status==='paused';
  const last=[...w.steps.slice(0,w.cursor)].reverse().find(s=>s.actual);
  const next=w.steps[w.cursor+1];const elapsed=Math.max(0,(w.paused_at??clock)-w.started_at-w.paused_seconds);
  let started='';try{started=new Intl.DateTimeFormat(language,{hour:'2-digit',minute:'2-digit',timeZone:timezone}).format(w.started_at*1000);}catch{started=new Date(w.started_at*1000).toLocaleTimeString(language,{hour:'2-digit',minute:'2-digit'});}
  const entries=w.steps.filter((s,i,all)=>i===0||s.exercise_instance!==all[i-1].exercise_instance);
  return <><div className="session-top"><button className="text-btn" onClick={onHome}>{uiText("← Тренировки")}</button><span>{uiText("Начало ")}{started} · {duration(elapsed)}</span></div><div className="session-name">{w.name}</div>
    <div className="progress" aria-label={uiText("Прогресс тренировки")}><i style={{width:`${w.cursor/w.steps.length*100}%`}}/></div>
    {paused?<section className="rest"><span className="eyebrow">{uiText("ТРЕНИРОВКА ПРИОСТАНОВЛЕНА")}</span><h1>{uiText("Пауза")}</h1><p>{step?.name}</p><button className="wide primary-action" disabled={disabled} onClick={()=>onAction('resume')}>{uiText("Продолжить тренировку")}</button></section>:rest?<section className="rest rest-stage" aria-label={uiText("Отдых")}><span className="eyebrow">{uiText("ПОДХОД СОХРАНЁН")}</span><h1>{uiText("Отдых")}</h1><div className="rest-count" role="timer" data-testid="rest-timer">{duration(w.rest_end_at!-clock)}</div><p>{uiText("Далее: ")}<strong>{step?.name}</strong><small>{uiText("Подход ")}{step?.set_number} / {step?.set_count}</small></p><button className="wide primary-action" disabled={disabled} onClick={()=>onAction('rest_skip')}>{uiText("Пропустить отдых →")}</button><button className="text-btn" disabled={disabled} onClick={()=>onAction('rest_add')}>{uiText("Добавить 30 секунд")}</button></section>:step?<CurrentSet key={step.id} workout={w} step={step} exercise={exercises.find(e=>e.id===step.exercise_id)} clock={clock} disabled={disabled} online={online} storageKey={`fitness:${userId}:input:${w.id}:${step.id}`} onAction={onAction} onTechnique={()=>onTechnique(step.exercise_id)}/>:<section className="rest"><h1>{uiText("Все подходы выполнены")}</h1><p>{disabled?uiText("Сохраняем тренировку…"):uiText("Осталось сохранить итог.")}</p>{!disabled&&<button className="wide" onClick={onFinish}>{uiText("Завершить тренировку")}</button>}</section>}
    {!paused&&!w.bout&&last&&step&&<LastSet key={last.id} step={last} disabled={disabled} onSave={v=>onAction('set_adjust',v)}/>}
    {!rest&&next&&<div className="up-next"><small>{uiText("ДАЛЕЕ")}</small><strong>{next.name}</strong><span>{uiText("Подход ")}{next.set_number} / {next.set_count}</span></div>}
    <section className="session-outline" aria-label={uiText("Упражнения тренировки")}><div className="section-heading"><h2>{uiText("В этой тренировке")}</h2><small>{w.steps.filter(s=>s.actual).length} / {w.steps.length}{uiText(" подходов")}</small></div><ol>{entries.map((s,i)=>{const sets=w.steps.filter(x=>x.exercise_instance===s.exercise_instance);const done=sets.filter(x=>x.actual).length;const skipped=sets.every(x=>x.skipped);const current=step?.exercise_instance===s.exercise_instance;return <li className={current?'is-current':done===sets.length?'is-done':''} key={s.exercise_instance} aria-current={current?'step':undefined}><span className="outline-index">{done===sets.length?'✓':String(i+1).padStart(2,'0')}</span><span className="grow"><strong>{s.name}</strong><small>{skipped?uiText("Пропущено"):`${done}${uiText(" из ")}${sets.length}${uiText(" подходов")}`}{current?uiText(" · сейчас"):''}</small></span></li>;})}</ol></section>
    <div className="session-controls">{!paused&&<button className="secondary wide" disabled={disabled} onClick={()=>onAction('pause')}>{uiText("Пауза")}</button>}<details><summary>{uiText("Другие действия")}</summary><button className="text-btn" disabled={disabled||paused||!step} onClick={()=>{if(confirm(uiText("Пропустить оставшиеся подходы этого упражнения?")))onAction('skip_exercise');}}>{uiText("Пропустить упражнение")}</button><button className="text-btn" disabled={disabled||!!w.bout} onClick={onFinish}>{uiText("Завершить досрочно")}</button><button className="text-btn danger" disabled={disabled} onClick={()=>{if(confirm(uiText("Отменить тренировку без сохранения в историю?")))onAction('cancel');}}>{uiText("Отменить тренировку")}</button></details></div>
  </>;
}

export function TrainingResult({workout:w,onHome,onDetails}:{workout:Workout;onHome:()=>void;onDetails:()=>void}) {
  return <section className="training-result"><div className="completion-mark">✓</div><span className="eyebrow">{uiText("ТРЕНИРОВКА СОХРАНЕНА")}</span><h1>{uiText("Готово!")}</h1><p>{w.name}</p><div className="result-facts"><div><strong>{w.steps.filter(s=>s.actual).length}</strong><span>{uiText("подходов")}</span></div><div><strong>{duration(w.duration_seconds)}</strong><span>{uiText("вся тренировка")}</span></div></div><p className="hint">{w.work_seconds!==undefined&&<>{uiText("Выполнение ")}{duration(w.work_seconds)}{uiText(" · отдых ")}{duration(w.rest_seconds_total||0)}</>}</p><button className="wide primary-action" onClick={onHome}>{uiText("К тренировкам →")}</button><button className="text-btn" onClick={onDetails}>{uiText("Посмотреть результат")}</button></section>;
}
