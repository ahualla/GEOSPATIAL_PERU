(() => {
'use strict';
const $=s=>document.querySelector(s);
let token=localStorage.getItem('gp_token')||'';
const apiInput=$('#api');apiInput.value=localStorage.getItem('gp_api')||'';
const api=()=>apiInput.value.trim().replace(/\/$/,'');
const headers=()=>({'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})});
function message(text,error=false){const el=$('#message');el.textContent=text;el.classList.remove('hidden','error');if(error)el.classList.add('error');}
async function call(path,opts={}){if(!api())throw Error('Primero configura la URL del backend.');const r=await fetch(api()+path,{...opts,headers:{...headers(),...(opts.headers||{})}});const data=await r.json().catch(()=>({}));if(!r.ok)throw Error(data.error||'No se pudo completar la solicitud.');return data;}
function session(user){$('#session').classList.toggle('hidden',!user);$('#welcome').textContent=user?'Sesión iniciada: '+user.name+' ('+user.email+')':'';}
async function loadCourses(){try{const d=await call('/api/courses');$('#courses').innerHTML=d.courses.map(c=>'<article class="course-row"><h3>'+esc(c.title)+'</h3><p>'+esc(c.description||'')+'</p><p><b>'+(c.price_pen===0?'Gratis':'S/ '+c.price_pen.toFixed(2))+'</b> · '+esc(c.duration||'')+'</p><button class="btn" data-enroll="'+esc(c.id)+'">Solicitar matrícula</button></article>').join('')||'<p>No hay cursos publicados.</p>'; }catch(e){$('#courses').textContent=e.message;}}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
async function loadMine(){if(!token){$('#enrollments').textContent='Inicia sesión para consultar tus matrículas.';return;}try{const d=await call('/api/my/enrollments');$('#enrollments').innerHTML=d.enrollments.map(e=>'<article class="course-row"><h3>'+esc(e.course_title)+'</h3><p>Estado: <b>'+esc(e.status)+'</b></p>'+(e.latest_score!==null?'<p>Última nota: '+e.latest_score+'/20</p>':'')+(e.certificate_available?'<button class="btn" data-cert="'+e.id+'">Obtener certificado</button>':'')+(e.status==='failed'?'<p>Contacta con soporte para solicitar autorización de un nuevo intento.</p>':'')+(e.certificate_eligible_at&&!e.certificate_available?'<p>Certificado disponible desde: '+new Date(e.certificate_eligible_at).toLocaleString('es-PE')+'</p>':'')+'</article>').join('')||'Todavía no tienes matrículas.';}catch(e){$('#enrollments').textContent=e.message;}}
$('#saveApi').onclick=()=>{localStorage.setItem('gp_api',api());$('#apiState').textContent=' Conexión guardada.';loadCourses();loadMine();};
$('#login').onsubmit=async e=>{e.preventDefault();try{const d=await call('/api/auth/login',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});token=d.access_token;localStorage.setItem('gp_token',token);session(d.user);message('Bienvenido al aula.');await loadMine();}catch(x){message(x.message,true);}};
$('#register').onsubmit=async e=>{e.preventDefault();try{const d=await call('/api/auth/register',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});message(d.message+' Ahora inicia sesión.');e.target.reset();}catch(x){message(x.message,true);}};
$('#logout').onclick=()=>{token='';localStorage.removeItem('gp_token');session(null);loadMine();message('Sesión cerrada.');};
document.addEventListener('click',async e=>{const enroll=e.target.closest('[data-enroll]');const cert=e.target.closest('[data-cert]');try{if(enroll){
if(!token)throw Error('Inicia sesión antes de solicitar matrícula.');
const catalog=await call('/api/courses');
const course=catalog.courses.find(x=>x.id===enroll.dataset.enroll);
let payment_reference='',payment_notes='';
if(course && Number(course.price_pen)>0){
payment_reference=window.prompt('Para solicitar este curso de pago, primero coordina el medio de pago con GEOSPATIAL_PERU por WhatsApp (+51 942 827 023). Luego escribe aquí el número de operación o referencia:');
if(payment_reference===null)return;
if(!payment_reference.trim())throw Error('Escribe la referencia de pago para enviar tu solicitud.');
payment_notes='El alumno declara haber realizado el pago; pendiente de validación administrativa.';
}
const d=await call('/api/enrollments',{method:'POST',body:JSON.stringify({course_id:enroll.dataset.enroll,payment_reference,payment_notes})});
message(d.message);await loadMine();
}if(cert){
const d=await call('/api/certificates/'+cert.dataset.cert);
const response=await fetch(api()+d.certificate_pdf_url,{headers:{Authorization:'Bearer '+token}});
if(!response.ok){const problem=await response.json().catch(()=>({}));throw Error(problem.error||'No se pudo descargar el certificado.');}
const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');
link.href=url;link.download='Certificado_GEOSPATIAL_PERU.pdf';document.body.appendChild(link);link.click();link.remove();
setTimeout(()=>URL.revokeObjectURL(url),1500);
}}catch(x){message(x.message,true);}});
if(api()){$('#apiState').textContent=' URL configurada.';loadCourses();}
if(token){call('/api/auth/me').then(d=>session(d.user)).catch(()=>{token='';localStorage.removeItem('gp_token');session(null);});loadMine();}
})();