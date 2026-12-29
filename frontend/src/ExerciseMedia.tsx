import {t as uiText} from "./locale";
import React, {useEffect, useRef, useState} from 'react';
import {Exercise} from './types';

export function Media({exercise,large=false}:{exercise?:Exercise;large?:boolean}) {
  const video=useRef<HTMLVideoElement>(null);
  const [failed,setFailed]=useState(false),[attempt,setAttempt]=useState(0);
  const [reduceMotion,setReduceMotion]=useState(()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const url=exercise?.animation_url;
  useEffect(()=>{setFailed(false);setAttempt(0);},[url]);
  useEffect(()=>{
    const preference=window.matchMedia('(prefers-reduced-motion: reduce)');
    const change=()=>{setReduceMotion(preference.matches);if(preference.matches)video.current?.pause();};
    // Returning to Telegram never overrides a user's manual pause.
    let resume=false;
    const visibility=()=>{
      const element=video.current;if(!element)return;
      if(document.hidden){resume=!element.paused;element.pause();}
      else if(resume&&!preference.matches){resume=false;void element.play().catch(()=>{});}
    };
    preference.addEventListener('change',change);document.addEventListener('visibilitychange',visibility);
    return()=>{preference.removeEventListener('change',change);document.removeEventListener('visibilitychange',visibility);};
  },[]);
  if(!url)return null;
  return <div className={'media '+(large?'large':'')}>
    {!failed?<video key={url+':'+attempt} ref={video} src={url} poster={exercise?.poster_url}
      aria-label={`${uiText("Демонстрация: ")}${exercise?.name}`} muted loop autoPlay={!reduceMotion} playsInline controls
      preload="metadata" onError={()=>setFailed(true)}/>:<>
        <img src={exercise?.poster_url} alt={`${uiText("Обложка: ")}${exercise?.name}`}/>
        <div className="media-notice"><p>{uiText("Не удалось загрузить демонстрацию.")}</p><button className="secondary"
          onClick={()=>{setFailed(false);setAttempt(v=>v+1);}}>{uiText("Повторить загрузку видео")}</button></div>
      </>}
  </div>;
}
