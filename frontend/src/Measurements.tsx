import React,{useState} from 'react';
import {api} from './api';
import {t} from './locale';
import type {User} from './types';

export function MeasurementsForm({user,onSave,onClose}:{user:User;onSave:(u:User)=>Promise<void>;onClose?:()=>void}){
  const [height,h]=useState(String(user.height_cm??'')),[mass,m]=useState(user.body_mass?.kg??'');
  const [age,a]=useState(String(user.age_years??'')),[sex,s]=useState<string>(user.calculation_sex??'');
  const [error,err]=useState(''),[busy,wait]=useState(false);
  return <form className="program-card" onSubmit={async e=>{
    e.preventDefault();if(busy)return;wait(true);err('');
    try{
      const u=await api<User>('/me/measurements','PUT',{operation_id:crypto.randomUUID(),height_cm:Number(height),kg:mass,age_years:Number(age),calculation_sex:sex});
      await onSave(u);
    }catch(e){err((e as Error).message);}finally{wait(false);}
  }}><h2>{onClose?t('Параметры тела'):t('Анкета перед первой тренировкой')}</h2><p>{t('Эти данные нужны для оценки калорий. Вес гантели задаётся отдельно.')}</p>
    <label>{t('Рост, см')}<input required type="number" min="50" max="260" value={height} onChange={e=>h(e.target.value)}/></label>
    <label>{t('Масса тела, кг')}<input required type="number" min="20" max="400" step=".01" value={mass} onChange={e=>m(e.target.value)}/></label>
    <label>{t('Возраст, лет')}<input required type="number" min="1" max="120" value={age} onChange={e=>a(e.target.value)}/></label>
    <label>{t('Пол для расчёта калорий')}<select required value={sex} onChange={e=>s(e.target.value)}>
    <option value="">{t('Выбери вариант')}</option><option value="male">{t('Мужской')}</option><option value="female">{t('Женский')}</option><option value="unspecified">{t('Не указывать')}</option></select></label>
    {error&&<p role="alert">{error}</p>}<button disabled={busy} className="primary wide">{t('Сохранить и продолжить')}</button>
    {onClose&&<button disabled={busy} type="button" className="text-button" onClick={onClose}>{t('Назад')}</button>}</form>;
}
