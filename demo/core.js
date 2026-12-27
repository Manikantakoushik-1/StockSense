export const sum = (rows, column) => rows.reduce((n,r)=>n+r[column],0);
export const total = rows => [0,1,2,3].map(i=>sum(rows,i));
export const periodTotals = (data,days) => total(data.daily.slice(-days));
export const skuTotals = (data,days) => data.products.map(p=>({...p,revenue:sum(p.daily.slice(-days),0),profit:sum(p.daily.slice(-days),1),units:sum(p.daily.slice(-days),2)})).sort((a,b)=>b.revenue-a.revenue);
export function plan({mean,std,stock,lead,review,service,reserved=0,onOrder=0}) {
  const z = {90:1.281551565545,95:1.644853626951,99:2.326347874041}[service];
  if(![mean,std,stock,lead,review,reserved,onOrder,z].every(Number.isFinite)||mean<0||std<0||stock<0||lead<1||lead>90||review<1||review>90||reserved<0||reserved>stock||onOrder<0) throw Error('Enter valid non-negative stock and policy values.');
  const safety=z*std*Math.sqrt(lead), reorder=mean*lead+safety,target=mean*(lead+review)+safety,available=stock-reserved,position=available+onOrder;
  return {safety,reorder,target,available,position,quantity:Math.ceil(Math.max(target-position,0)),cover:mean?available/mean:null,status:available<=0?'Out of stock':position<=reorder?'Reorder now':position<=target?'Low stock':'Healthy'};
}
