import messages from '../../app/locales/en.json';

export type Language = 'ru' | 'en';
const strings: Record<string,string> = messages;
// Telegram's client data is only a display hint until signed login returns the profile.
const telegramUser=window.Telegram?.WebApp.initDataUnsafe?.user;
const storageKey='gymfrog.language.'+(telegramUser?.id??'preview');
const cached=sessionStorage.getItem(storageKey);
const initial=telegramUser?.language_code?.trim().toLowerCase().split(/[-_]/)[0];
export const language: Language = cached==='en'||cached==='ru'?cached:initial==='en'?'en':'ru';
document.documentElement.lang=language;
document.title=language==='en'?'GymFrog — Workout diary':'GymFrog — Дневник тренировок';

export function applyLanguage(next:Language) {
  if(!next)return false;
  sessionStorage.setItem(storageKey,next);
  if(next===language)return false;
  location.reload();
  return true;
}

export function t(text:string) {
  if(language==='ru')return text;
  const key=text.trim();
  return Object.hasOwn(strings,key)?text.replace(key,()=>strings[key]):text;
}

const builtins=new Set(["6491c13a-74bd-5760-aeaa-a76992e833dd", "16af49fa-90eb-534c-8666-3d5e9d0ecc71", "8c0adfbe-a4f5-59dd-aeb2-57fecdaa061e", "4c9345ad-084d-5594-85b1-1a396b22deef"]);
export function localizedData(data:unknown, builtin=false):unknown {
  if(language==='ru'||data===null||typeof data!=='object')return data;
  if(Array.isArray(data))return data.map(row=>localizedData(row,builtin));
  const obj=data as Record<string,unknown>;
  const template=builtin||obj.builtin===true||builtins.has(String(obj.program_id));
  const named=('code' in obj && 'met' in obj)||template||!!obj.exercise_id||!!obj.muscle_id||('equipment' in obj && 'measurement' in obj);
  return Object.fromEntries(Object.entries(obj).map(([key,value])=>{
    if(typeof value==='string' && ((key==='name'&&named)||(key==='day_name'&&template)||['description','variant','notes','group','equipment','equipment_label','activity_label'].includes(key)))return [key,t(value)];
    if(key==='groups'&&Array.isArray(value))return [key,value.map(s=>t(s))];
    return [key,localizedData(value,template && key==='days')];
  }));
}


export function errorText(message:string) {
  if(language==='en'){
    const limit=message.match(/^На бесплатном тарифе можно сохранить до (\d+) своих тренировок/);
    if(limit)return `The free plan allows ${limit[1]} personal workouts. Edit or delete one to make room.`;
    const history=message.match(/^На бесплатном тарифе доступны последние (\d+)/);
    if(history)return `The free plan shows your last ${history[1]} workouts.`;
  }
  return t(message);
}
