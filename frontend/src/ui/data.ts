import {t as uiText,language} from "../locale";
import type {Exercise,Program,Workout,LoadSummary,Calories,Command} from '../types';
export type {Program,Workout,LoadSummary,Calories,Command};
export type Ex=Exercise;
export type Catalogue={exercises:Ex[];groups:string[];muscles:Record<string,string>};
export type Estimate={muscles:LoadSummary;calories:Calories};
export const uid=()=>crypto.randomUUID();
export const time=(n:number)=>`${Math.floor(Math.max(0,n)/60)}:${String(Math.floor(Math.max(0,n)%60)).padStart(2,'0')}`;
export const num=(n:number)=>new Intl.NumberFormat(language,{maximumFractionDigits:1}).format(n);
export const kcal=(n:number|null|undefined)=>n==null?'—':n>0&&n<5?'< 5':`≈ ${Math.round(n/5)*5}`;
export const plural=(n:number,a:string,b:string,c:string)=>document.documentElement.lang==='en'?`${n} ${n===1?a:b}`:`${n} ${n%100>=11&&n%100<=14?c:n%10===1?a:n%10>=2&&n%10<=4?b:c}`;
export const countExercises=(n:number)=>plural(n,uiText("упражнение"),uiText("упражнения"),uiText("упражнений"));
export const countSets=(n:number)=>plural(n,uiText("подход"),uiText("подхода"),uiText("подходов"));
export function copyProgram(p:Program):Program{return {version:0,name:p.name,days:p.days.map(d=>({...structuredClone(d),id:uid(),exercises:d.exercises.map(e=>({...structuredClone(e),id:uid()}))}))};}
