import {t as uiText} from "./locale";
import {localizedData,errorText} from './locale';
let bearer = '';
export const setToken = (token:string) => { bearer = token; };
export class ApiError extends Error { constructor(public status:number, message:string) { super(message); } }
export async function api<T>(path:string, method='GET', body?:unknown):Promise<T> {
  const response = await fetch('/fitness/api/v1'+path, {method, headers:{'Content-Type':'application/json',...(bearer?{'Authorization':'Bearer '+bearer}:{})},body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(15000)});
  const data = await response.json();
  if (!response.ok) throw new ApiError(response.status, typeof data.detail==='string'?errorText(data.detail):uiText("Проверьте заполненные поля"));
  return localizedData(data) as T;
}
export function duration(value:number) { const seconds=Math.max(0,Math.ceil(value)); return `${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`; }
