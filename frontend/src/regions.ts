import mapping from '../../app/report_regions.json';
import {t} from './locale';

export const regionNames=Object.fromEntries(Object.keys(mapping).map(region=>[region,t(region)]));
export const regionOf:Record<string,string>=Object.fromEntries(Object.entries(mapping).flatMap(([region,ids])=>ids.map(id=>[id,region])));
