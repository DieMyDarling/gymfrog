import {regionNames,regionOf} from './regions';
import {MeasurementsForm} from './Measurements';
import {t as uiText,language} from "./locale";
import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {get, set, del} from 'idb-keyval';
import {applyLanguage} from './locale';
import {api, ApiError, duration, setToken} from './api';
import {ExerciseMuscles, MuscleLoad, MuscleResult} from './MuscleLoad';
import {ActivitySelect,BodyMassSettings,CalorieCard,EffortSelect,FinishWorkout,effortName,kcal} from './Energy';
import {Day, Exercise, LoadMode, Pending, PlannedSet, Program, Step, User, Workout, HistoryItem, HistoryPage, Statistics, Command, modeNames} from './types';
import {Progress} from './Progress';
import {pendingWorkout} from './Training';
import {Home,Preview} from './ui/Home';
import {Editor} from './ui/Editor';
import {Session} from './ui/Session';
import {Settings,Preferences} from './ui/Settings';
import {History,WorkoutDetail} from './ui/History';
import {Brand,Icon,PageBar,Technique,Thumb} from './ui/components';
import {Catalogue,copyProgram,countExercises} from './ui/data';
import {Media} from './ExerciseMedia';
import './ui/style.css';
import './ui/account.css';

declare global { interface Window { Telegram?:{WebApp:{initData:string;initDataUnsafe?:{user?:{id:number;language_code?:string}};ready:()=>void;expand:()=>void;onEvent:(name:string,cb:()=>void)=>void;offEvent:(name:string,cb:()=>void)=>void;safeAreaInset?:{top:number;bottom:number};contentSafeAreaInset?:{top:number;bottom:number};colorScheme?:string;themeParams?:Record<string,string>;BackButton?:{show:()=>void;hide:()=>void;onClick:(cb:()=>void)=>void;offClick:(cb:()=>void)=>void};HapticFeedback?:{notificationOccurred:(type:string)=>void};}} } }
type View = 'language'|'launch'|'result'|'profile'|'preferences'|'progress'|'home'|'programs'|'history'|'settings'|'editor'|'catalog'|'workout'|'detail';
const uuid=()=>crypto.randomUUID();
const newDay=(n:number):Day=>({id:uuid(),name:`${uiText("День ")}${n}`,exercises:[]});
const emptyProgram=():Program=>({version:0,name:uiText("Моя программа"),days:[newDay(1)]});


function App() {
  const [showMeasurements,setShowMeasurements]=useState(false);
  const [user,setUser]=useState<User|null>(null),[preview,setPreview]=useState(false),[loading,setLoading]=useState(true);
  const [templates,setTemplates]=useState<Program[]>([]),[launch,setLaunch]=useState<{program:Program;day:Day}|null>(null);
  const [detailBack,setDetailBack]=useState<View>('history'),[muscle,setMuscle]=useState('');
  const [view,setView]=useState<View>('home'),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [exercises,setExercises]=useState<Exercise[]>([]),[groups,setGroups]=useState<string[]>([]),[programs,setPrograms]=useState<Program[]>([]),[history,setHistory]=useState<HistoryItem[]>([]);
  const [historyCursor,setHistoryCursor]=useState<string|null>(null),[totals,setTotals]=useState<Statistics>({workouts:0,sets:0,duration_seconds:0,volume_kg:'0'});
  const [pendingBlocked,setPendingBlocked]=useState(false),[finishing,setFinishing]=useState(false);
  const [sound,setSound]=useState(false),audio=useRef<AudioContext|null>(null),alerted=useRef(new Set<string>());
  const [workout,setWorkout]=useState<Workout|null>(null),[detail,setDetail]=useState<Workout|null>(null),[pending,setPending]=useState<Pending|null>(null);
  const [draft,setDraft]=useState<Program|null>(null),[draftReady,setDraftReady]=useState(false),[dayIndex,setDayIndex]=useState(0);
  const [query,setQuery]=useState(''),[group,setGroup]=useState(uiText("Все")),[picking,setPicking]=useState(false),[selected,setSelected]=useState<Exercise|null>(null);
  const [clock,setClock]=useState(Date.now()/1000),[offset,setOffset]=useState(0),[online,setOnline]=useState(navigator.onLine);
  const syncing=useRef(false),acting=useRef(false),jobRunning=useRef(false),revision=useRef(0),pendingRef=useRef<Pending|null>(null),userRef=useRef<User|null>(null), draftLoaded=useRef(false);
  pendingRef.current=pending;
  const key=(name:string)=>`fitness:${userRef.current?.id}:${name}`;
  const clockNow=clock+offset;
  const acceptWorkout=(w:Workout|null)=>{revision.current++;setWorkout(w);if(w)setOffset(w.server_time-Date.now()/1000);};
  const exById=(id:string)=>exercises.find(e=>e.id===id);
  const catalogue:Catalogue={exercises,groups,muscles:regionNames};
  const presetLimit=user?.access.custom_presets??3;
  const presetLimitReached=programs.length>=presetLimit;

  async function refresh() {
    const expectedRevision=revision.current;
    const [ps,ws,ts]=await Promise.all([api<Program[]>('/programs'),api<Workout|null>('/sessions/active'),api<Program[]>('/templates')]);
    setPrograms(ps);setTemplates(ts);if(revision.current===expectedRevision)acceptWorkout(ws);
  }

  useEffect(()=>{window.scrollTo({top:0,behavior:'instant'});},[view]);

  async function openHistory(id:string,from:View='history') {await run(async()=>{setDetailBack(from);setDetail(await api<Workout>(`/sessions/${id}`));setView('detail');});}
  async function loadMore() {if(!historyCursor)return;await run(async()=>{const page=await api<HistoryPage>('/history/page?cursor='+encodeURIComponent(historyCursor));setHistory(old=>[...old,...page.items.filter(item=>!old.some(w=>w.id===item.id))]);setHistoryCursor(page.next_cursor);});}
  async function initialize() {
    setLoading(true);setError('');
    try {
      const config=await api<{preview:boolean}>('/config');setPreview(config.preview);
      const tg=window.Telegram?.WebApp;
      if(!tg?.initData&&!config.preview)throw new Error(uiText("Открой приложение из Telegram."));
      const auth=await api<{token:string;user:User}>(tg?.initData?'/auth/telegram':'/auth/preview','POST',tg?.initData?{init_data:tg.initData}:undefined);
      if(applyLanguage(auth.user.language))return;
      setToken(auth.token);userRef.current=auth.user;setUser(auth.user);
      const catalogue=await api<{groups:string[];exercises:Exercise[];archived_exercises?:Exercise[]}>('/exercises');setExercises([...catalogue.exercises,...(catalogue.archived_exercises||[])]);setGroups(catalogue.groups);
      const [savedDraft,savedPending]=await Promise.all([get<Program>(key('draft')),get<Pending>(key('pending'))]);
      setDraft(savedDraft||null);setDraftReady(!!savedDraft);draftLoaded.current=true;
      setPending(savedPending||null);setPendingBlocked(false);
      await refresh();
      await del(key('session-start'));
      tg?.ready();tg?.expand();
    } catch(e) {setError(e instanceof ApiError&&e.status===404?uiText("Откройте приложение кнопкой в Telegram-боте."):String((e as Error).message));}
    finally {setLoading(false);}
  }
  useEffect(()=>{void initialize();const timer=setInterval(()=>setClock(Date.now()/1000),500);const network=()=>setOnline(navigator.onLine);window.addEventListener('online',network);window.addEventListener('offline',network);
    const tg=window.Telegram?.WebApp;const viewport=()=>{document.documentElement.style.setProperty('--safe-top',`${Math.max(tg?.safeAreaInset?.top||0,tg?.contentSafeAreaInset?.top||0)}px`);document.documentElement.style.setProperty('--safe-bottom',`${Math.max(tg?.safeAreaInset?.bottom||0,tg?.contentSafeAreaInset?.bottom||0)}px`);};viewport();tg?.onEvent('safeAreaChanged',viewport);tg?.onEvent('contentSafeAreaChanged',viewport);
    return()=>{clearInterval(timer);window.removeEventListener('online',network);window.removeEventListener('offline',network);tg?.offEvent('safeAreaChanged',viewport);tg?.offEvent('contentSafeAreaChanged',viewport);};},[]);
  useEffect(()=>{if(draftLoaded.current&&draft)void set(key('draft'),draft).catch(()=>setError(uiText("Не удалось сохранить черновик на устройстве")));},[draft]);
  useEffect(()=>{const tg=window.Telegram?.WebApp;const theme=()=>{document.documentElement.dataset.theme=tg?.colorScheme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');};theme();tg?.onEvent('themeChanged',theme);return()=>tg?.offEvent('themeChanged',theme);},[]);
  useEffect(()=>{
    if(!workout||workout.status!=='active')return;
    for(const end of [workout.rest_end_at,workout.bout?.started_at,workout.timer_end_at]) {
      if(!end||end>clockNow)continue;
      const marker=workout.id+':'+end;if(alerted.current.has(marker))continue;alerted.current.add(marker);
      if(clockNow-end>2||document.visibilityState!=='visible')continue;
      try{window.Telegram?.WebApp.HapticFeedback?.notificationOccurred('success');}catch{/* Unsupported Telegram client. */}
      const ctx=audio.current;if(sound&&ctx?.state==='running'){const osc=ctx.createOscillator(),gain=ctx.createGain();osc.frequency.value=660;gain.gain.setValueAtTime(.08,ctx.currentTime);gain.gain.exponentialRampToValueAtTime(.001,ctx.currentTime+.3);osc.connect(gain);gain.connect(ctx.destination);osc.start();osc.stop(ctx.currentTime+.3);}
    }
  },[workout,clockNow,sound]);
  async function toggleSound(){if(sound){setSound(false);return;}try{audio.current??=new AudioContext();await audio.current.resume();setSound(audio.current.state==='running');}catch{setError(uiText("Звук недоступен в этом клиенте Telegram"));}}
  useEffect(()=>{const reconcile=()=>{if(document.visibilityState==='visible'&&userRef.current&&navigator.onLine&&!syncing.current&&!pendingRef.current&&!acting.current&&!jobRunning.current)void refresh().catch(e=>setError(e.message));};document.addEventListener('visibilitychange',reconcile);return()=>document.removeEventListener('visibilitychange',reconcile);},[]);

  async function sync(item:Pending) {
    if(syncing.current)return;syncing.current=true;
    try {
      await api<Workout>(`/sessions/${item.workout_id}/actions`,'POST',item.command);
      const fresh=await api<Workout>(`/sessions/${item.workout_id}`);
      await del(key('pending'));setPending(null);setPendingBlocked(false);setError('');acceptWorkout(fresh);
      if(fresh.status==='completed'){setFinishing(false);setDetail(fresh);setView('result');await refresh();}
      if(fresh.status==='cancelled'){setView('home');await refresh();}
    } catch(e) {
      if(e instanceof ApiError) {setError(e.message); if(e.status>=400&&e.status<500&&e.status!==429)setPendingBlocked(true); if(e.status===409) {try{acceptWorkout(await api<Workout>(`/sessions/${item.workout_id}`));}catch{/* Keep the pending operation until explicitly reconciled. */}}}
      else setError(uiText("Действие сохранено на устройстве. Повторим отправку, когда появится связь."));
    } finally {syncing.current=false;}
  }
  useEffect(()=>{if(!pending||!online||pendingBlocked||loading)return;void sync(pending);const timer=setInterval(()=>{void sync(pending);},10000);return()=>clearInterval(timer);},[pending,online,pendingBlocked,loading]);

  async function run(job:()=>Promise<void>){if(jobRunning.current)return;jobRunning.current=true;setBusy(true);setError('');try{await job();}catch(e){setError((e as Error).message);}finally{jobRunning.current=false;setBusy(false);}}
  async function act(kind:string,values:Partial<Command>={}) {
    if(!workout||pending||busy||acting.current)return;
    acting.current=true;
    const step=workout.steps[workout.cursor];
    const fields=kind==='complete'?['activity','duration_seconds','duration_confirmed']:['step_id','reps','seconds','weight','effort'];
    const payload=Object.fromEntries(Object.entries(values).filter(([name])=>fields.includes(name)));
    const item:Pending={workout_id:workout.id,command:{operation_id:uuid(),version:workout.version,kind,...(step?{step_id:step.id}:{}),...payload,occurred_at:Date.now()/1000+offset}};
    try {await set(key('pending'),item);setPendingBlocked(false);setPending(item);await sync(item);}catch{setError(uiText("Не удалось сохранить действие на устройстве. Подход ещё не отправлен."));}finally{acting.current=false;}
  }
  function edit(p?:Program) {if(!p?.id&&presetLimitReached){setError(`${uiText("Бесплатно можно сохранить до ")}${presetLimit}${uiText(" своих тренировок. Можно изменить или удалить одну из них.")}`);return;}setDraft(p?structuredClone(p):emptyProgram());setDraftReady(true);setDayIndex(0);setView('editor');}
  function changeDraft(fn:(p:Program)=>void){setDraft(old=>{const next=structuredClone(old!);fn(next);return next;});}
  async function saveDraft(value?:Program){const draft=value||undefined; if(!draft)return;await run(async()=>{
    if(!draft.name.trim()||draft.days.some(d=>!d.name.trim()||!d.exercises.length))throw new Error(uiText("Назовите программу и добавьте хотя бы одно упражнение в каждый день"));
    const content={version:draft.version,program:{name:draft.name,days:draft.days}};
    const signature=JSON.stringify([draft.id,content]);
    const prior=await get<{signature:string;operation_id:string}>(key('program-save'));
    const operation_id=prior?.signature===signature?prior.operation_id:uuid();
    await set(key('program-save'),{signature,operation_id});
    const body={operation_id,...content};
    await api<Program>(draft.id?`/programs/${draft.id}`:'/programs',draft.id?'PUT':'POST',body);
    draftLoaded.current=false;await Promise.all([del(key('draft')),del(key('program-save'))]);setDraft(null);setDraftReady(false);draftLoaded.current=true;await refresh();setView('home');
  });}
  async function start(p:Program,day:Day){if(!user?.body_mass||!user.height_cm||!user.calculation_sex){setShowMeasurements(true);return;}await startReady(p,day);}
  async function startReady(p:Program,day:Day){await run(async()=>{const signature=JSON.stringify([p.id,day.id]);const prior=await get<{signature:string;operation_id:string}>(key('session-start'));const operation_id=prior?.signature===signature?prior.operation_id:uuid();await set(key('session-start'),{signature,operation_id});const w=await api<Workout>('/sessions','POST',{operation_id,program_id:p.id,day_id:day.id});acceptWorkout(w);await del(key('session-start'));setView('workout');});}
  function addExercise(ex:Exercise){changeDraft(p=>p.days[dayIndex].exercises.push({id:uuid(),exercise_id:ex.id,load_mode:ex.default_load_mode,sets:Array.from({length:3},()=>({reps:12,seconds:30,weight:'0',rest:user?.rest_seconds??60}))}));setPicking(false);setView('editor');}
  const completed=totals.workouts;

  const totalMinutes=Math.round(totals.duration_seconds/60);
  const date=(stamp:number)=>{try{return new Intl.DateTimeFormat(language,{dateStyle:'medium',timeZone:user?.timezone||'UTC'}).format(stamp*1000);}catch{return new Intl.DateTimeFormat(language,{dateStyle:'medium',timeZone:'UTC'}).format(stamp*1000);}};

  useEffect(()=>{const b=window.Telegram?.WebApp.BackButton;if(!b)return;const back=()=>{if(selected)setSelected(null);else if(finishing)setFinishing(false);else if(view==='detail')setView(detailBack);else if(view==='editor')setView('programs');else setView(['home','settings','launch','workout','result'].includes(view)?'home':'settings');};if(view==='home'&&!selected&&!finishing)b.hide();else b.show();b.onClick(back);return()=>b.offClick(back);},[view,selected,finishing,detailBack]);
  if(loading)return <div className="app loading-screen"><Brand/><p>{uiText("Загружаем тренировки…")}</p></div>;
  if(!user||!exercises.length)return <div className="app loading-screen"><Brand/><h1>{uiText("Твои тренировки")}</h1><p>{error||uiText("Открой приложение из Telegram.")}</p><button className="text-button" onClick={()=>void initialize()}>{uiText("Повторить вход")}</button></div>;
  if(!user.height_cm||!user.body_mass||!user.age_years||!user.calculation_sex)return <main className="app"><MeasurementsForm user={user} onSave={async u=>{setUser(u);userRef.current=u;await refresh();}}/></main>;
  const active=!!workout&&['active','paused'].includes(workout.status);
  const shown=exercises.filter(e=>!e.archived&&(group===uiText("Все")||e.group===group)&&(!muscle||e.muscle_profile?.contributions.some(c=>regionOf[c.muscle_id]===muscle))&&e.name.toLocaleLowerCase(language).includes(query.toLocaleLowerCase(language)));
  const open=(p:Program)=>{setLaunch({program:p,day:p.days[0]});setView('launch');setError('');};
  const editTemplate=(p:Program)=>edit(p.builtin?copyProgram(p):p);
  return <div className={'app view-'+view}><header className="app-header"><button className="brand-button" aria-label={uiText("На главную")} onClick={()=>setView('home')}><Brand/></button><button className="icon-button settings-button" aria-label={uiText("Настройки")} onClick={()=>setView('settings')}><Icon name="settings" size={21}/></button></header><main>
  {preview&&<p className="environment-note">{uiText("Тестовый вход · данные пилота")}</p>}{!online&&<div className="notice" role="status">{uiText("Нет связи. Введённые значения сохраняются на устройстве.")}</div>}{error&&<div className="notice" role="alert">{error}<button onClick={()=>setError('')}>{uiText("Скрыть")}</button>{pendingBlocked&&<button onClick={()=>void initialize()}>{uiText("Повторить вход")}</button>}</div>}
  {pending&&<div className="notice pending-note" role="status"><span>{uiText("Ожидает сохранения: ")}{['set','bout_finish'].includes(pending.command.kind)?uiText("подход"):uiText("изменение тренировки")}.</span><button onClick={()=>void sync(pending)}>{uiText("Повторить отправку")}</button>{pendingBlocked&&<button onClick={()=>void run(async()=>{if(!confirm(uiText("Проверь, сохранился ли подход. Убрать повторную отправку с этого устройства?")))return;await del(key('pending'));setPending(null);setPendingBlocked(false);await refresh();})}>{uiText("Проверить и убрать повтор")}</button>}</div>}
  {view==='home'&&<Home programs={programs} templates={templates} catalogue={catalogue} workout={workout} limit={presetLimit} onOpen={open} onResume={()=>setView('workout')} onManage={()=>setView('programs')}/>}
  {view==='launch'&&launch&&!showMeasurements&&<Preview {...launch} catalogue={catalogue} hasActive={active} busy={busy||!!pending} onDay={day=>setLaunch({...launch,day})} onBack={()=>setView('home')} onStart={()=>active?setView('workout'):void start(launch.program,launch.day)} onEdit={()=>editTemplate(launch.program)} onTechnique={setSelected}/>}
  {view==='editor'&&draft&&<Editor key={draft.id||'new'} initial={draft} catalogue={catalogue} restSeconds={user.rest_seconds} busy={busy} onBack={()=>setView('programs')} onChange={p=>{setDraft(p);setDraftReady(true);}} onSave={p=>void saveDraft(p)} onTechnique={setSelected}/>}
  {view==='programs'&&<><PageBar title={uiText("Настройки")} onBack={()=>setView('settings')}/><div className="screen-heading"><span className="eyebrow">{uiText("ТВОЙ ПЛАН")}</span><h1>{uiText("Мои тренировки")}</h1><p>{uiText("Сохранено ")}{programs.length}{uiText(" из ")}{presetLimit}{uiText(" своих тренировок.")}</p></div>{draftReady&&<button className="draft-card" onClick={()=>setView('editor')}><Icon name="edit"/><span>{uiText("Продолжить черновик")}<strong>{draft?.name}</strong></span><Icon name="arrow"/></button>}{programs.map(p=><section className="manage-program" key={p.id}><div className="section-title"><h2>{p.name}</h2><button className="icon-button" aria-label={uiText("Редактировать ")+p.name} onClick={()=>edit(p)}><Icon name="edit"/></button></div><p className="hint">{p.days.length}{uiText(" дн. · ")}{countExercises(p.days.flatMap(d=>d.exercises).length)}</p><div className="row"><button className="text-button" onClick={()=>edit(p)}>{uiText("Редактировать")}</button><button className="text-button" onClick={()=>open(p)}>{uiText("Открыть")}<Icon name="arrow" size={16}/></button><button className="icon-button danger" disabled={busy} aria-label={uiText("Удалить ")+p.name} onClick={()=>{if(confirm(uiText("Удалить программу? История тренировок сохранится.")))void run(async()=>{await api(`/programs/${p.id}?version=${p.version}`,'DELETE');await refresh();});}}><Icon name="trash" size={17}/></button></div></section>)}<button className="primary wide" disabled={presetLimitReached||busy} onClick={()=>edit()}>{uiText("Создать тренировку")}<Icon name="plus"/></button>{presetLimitReached&&<p className="hint">{uiText("Лимит достигнут. Можно изменить существующий комплекс или удалить один.")}</p>}<section className="template-settings"><div className="section-title"><h2>{uiText("Готовые тренировки")}</h2></div><p className="hint">{uiText("Изменения сохраняются в своей копии.")}</p>{templates.map(p=><div className="manage-row" key={p.id}><span className="grow"><strong>{p.name}</strong><small>{countExercises(p.days[0].exercises.length)}</small></span><button className="text-button" disabled={presetLimitReached} onClick={()=>editTemplate(p)}>{uiText("Настроить копию")}</button></div>)}</section></>}
  {(showMeasurements&&view==='launch')&&<MeasurementsForm user={user} onClose={()=>{setShowMeasurements(false);setView('home');}} onSave={async u=>{setUser(u);userRef.current=u;setShowMeasurements(false);if(view==='launch'&&launch)await startReady(launch.program,launch.day);else await refresh();}}/>}
  {view==='workout'&&workout&&user.height_cm&&user.body_mass&&user.calculation_sex&&<Session w={pendingWorkout(workout,pendingBlocked?null:pending)} catalogue={catalogue} clock={pending?.command.kind==='pause'&&!pendingBlocked?pending.command.occurred_at!:clockNow} disabled={!!pending||busy} online={online} userId={user.id} timezone={user.timezone} onAction={(kind,v)=>void act(kind,v)} onBack={()=>setView('home')} onTechnique={setSelected} onFinish={()=>setFinishing(true)} onDetails={()=>{}}/>}
  {view==='result'&&detail&&<Session w={detail} catalogue={catalogue} clock={clockNow} disabled={false} online={online} userId={user.id} timezone={user.timezone} onAction={()=>{}} onBack={()=>setView('home')} onTechnique={setSelected} onFinish={()=>{}} onDetails={()=>{setDetailBack('result');setView('detail');}}/>}
  {view==='settings'&&<Settings user={user} onBack={()=>setView('home')} onOpen={setView}/>}
  {view==='language'&&<><PageBar title={uiText("Настройки")} onBack={()=>setView('settings')}/><h1>Язык / Language</h1><div className="settings-menu">{(['ru','en'] as const).map(lang=><button key={lang} lang={lang} className="menu-row" disabled={busy} aria-pressed={user.language===lang} onClick={()=>void run(async()=>{const saved=await api<User>('/me/language/'+lang,'PUT');if(!applyLanguage(saved.language))setView('settings');})}><span className="grow">{lang==='ru'?'Русский':'English'}</span>{user.language===lang&&<Icon name="check"/>}</button>)}</div></>}
  {view==='preferences'&&<Preferences user={user} busy={busy} sound={sound} onSound={()=>void toggleSound()} onBack={()=>setView('settings')} onSave={values=>void run(async()=>{const saved=await api<User>('/me','PATCH',values);setUser(saved);userRef.current=saved;setView('settings');})}/>}
  {view==='profile'&&<><PageBar title={uiText("Настройки")} onBack={()=>setView('settings')}/><div className="screen-heading"><span className="eyebrow">{uiText("ТВОИ ИЗМЕРЕНИЯ")}</span><h1>{uiText("Профиль и измерения")}</h1><p>{user.name}</p></div><button className="outline-button" onClick={()=>setShowMeasurements(true)}>{uiText("Редактировать профиль")}</button>{showMeasurements&&<MeasurementsForm user={user} onClose={()=>setShowMeasurements(false)} onSave={async u=>{setUser(u);userRef.current=u;setShowMeasurements(false);await refresh();}}/>}<BodyMassSettings user={user} onSaved={u=>{setUser(u);userRef.current=u;}}/></>}
  {view==='history'&&<History user={user} onBack={()=>setView('settings')} onOpen={id=>void openHistory(id,'history')}/>}
  {view==='detail'&&detail&&<WorkoutDetail w={detail} exercises={exercises} timezone={user.timezone} onBack={()=>setView(detailBack)}/>}
  {view==='progress'&&<><PageBar title={uiText("Настройки")} onBack={()=>setView('settings')}/><Progress onOpenWorkout={id=>void openHistory(id,'progress')} onSettings={()=>setView('profile')}/></>}
  {view==='catalog'&&<><PageBar title={uiText("Настройки")} onBack={()=>setView('settings')}/><div className="screen-heading"><span className="eyebrow">{uiText("ТЕХНИКА И МЫШЦЫ")}</span><h1>{uiText("Упражнения")}</h1></div><label className="search-box"><Icon name="search"/><input aria-label={uiText("Поиск упражнений")} placeholder={uiText("Название упражнения")} value={query} onChange={e=>setQuery(e.target.value)}/></label><div className="group-chips" aria-label={uiText("Группы упражнений")}>{[uiText("Все"),...groups].map(g=><button key={g} className={g===group?'selected':''} onClick={()=>setGroup(g)}>{g}</button>)}</div><label>{uiText("Какая мышца работает")}<select aria-label={uiText("Фильтр по мышце")} value={muscle} onChange={e=>setMuscle(e.target.value)}><option value="">{uiText("Все мышцы")}</option>{Object.entries(catalogue.muscles).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label><div className="picker-list">{shown.map(ex=><button className="picker-row exercise-tile" key={ex.id} onClick={()=>setSelected(ex)}><Thumb ex={ex}/><span className="grow"><strong>{ex.name}</strong><small>{ex.group} · {ex.equipment}</small></span><Icon name="info" size={18}/></button>)}{!shown.length&&<p className="empty-state">{uiText("По этим фильтрам ничего не найдено.")}</p>}</div></>}
  </main>{finishing&&workout&&<FinishWorkout workout={workout} clock={clockNow} disabled={!!pending||busy} onClose={()=>setFinishing(false)} onFinish={v=>void act('complete',v)}/>} {selected&&<Technique ex={selected} onClose={()=>setSelected(null)}/>}</div>;
}
createRoot(document.getElementById('root')!).render(<App/>);
