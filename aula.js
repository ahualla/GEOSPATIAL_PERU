(() => {
'use strict';
const $=s=>document.querySelector(s);
let token=localStorage.getItem('gp_token')||'';
const DEFAULT_API='https://geospatial-peru-aula-nnp1.onrender.com';
const apiInput=$('#api');apiInput.value=localStorage.getItem('gp_api')||DEFAULT_API;
const api=()=>apiInput.value.trim().replace(/\/$/,'');
const headers=()=>({'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})});
function message(text,error=false){const el=$('#message');el.textContent=text;el.classList.remove('hidden','error');if(error)el.classList.add('error');}
async function call(path,opts={}){if(!api())throw Error('Primero configura la URL del backend.');const r=await fetch(api()+path,{...opts,headers:{...headers(),...(opts.headers||{})}});const data=await r.json().catch(()=>({}));if(!r.ok)throw Error(data.error||'No se pudo completar la solicitud.');return data;}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function session(user){$('#session').classList.toggle('hidden',!user);$('#welcome').textContent=user?'Sesión iniciada: '+user.name+' ('+user.email+')':'';}
async function loadCourses(){try{
const d=await call('/api/courses');
$('#courses').innerHTML=d.courses.map(c=>'<article class="course-row" id="course-'+esc(c.id)+'"><h3>'+esc(c.title)+'</h3><p>'+esc(c.description||'')+'</p><p><b>'+(c.price_pen===0?'Gratis':'S/ '+c.price_pen.toFixed(2))+'</b> · '+esc(c.duration||'')+'</p><button class="btn" data-enroll="'+esc(c.id)+'">Solicitar matrícula</button></article>').join('')||'<p>No hay cursos publicados.</p>';
const selected=new URLSearchParams(window.location.search).get('course');
if(selected){const card=document.getElementById('course-'+selected);if(card){card.scrollIntoView({behavior:'smooth',block:'center'});card.style.borderColor='#0e9aa7';message('Curso seleccionado. Inicia sesión o crea tu cuenta para solicitar matrícula.');}}
}catch(e){$('#courses').textContent=e.message;}}
async function loadMine(){if(!token){$('#enrollments').textContent='Inicia sesión para consultar tus matrículas.';return;}try{const d=await call('/api/my/enrollments');$('#enrollments').innerHTML=d.enrollments.map(e=>{
const canLearn=['approved','completed','retake_authorized'].includes(e.status);
const canExam=['approved','retake_authorized'].includes(e.status);
return '<article class="course-row"><h3>'+esc(e.course_title)+'</h3><p>Estado: <b>'+esc(e.status)+'</b></p>'+(e.latest_score!==null?'<p>Última nota: '+e.latest_score+'/20</p>':'')+(canLearn?'<button class="btn" data-lessons="'+e.id+'">Entrar al aula</button> ':'')+(canExam?'<button class="btn ghost" data-exam="'+e.id+'">Rendir evaluación</button> ':'')+(e.certificate_available?'<button class="btn" data-cert="'+e.id+'">Obtener certificado PDF</button>':'')+(e.status==='failed'?'<p>Contacta con soporte para solicitar autorización para volver a rendir.</p>':'')+(e.certificate_eligible_at&&!e.certificate_available?'<p>Certificado disponible desde: '+new Date(e.certificate_eligible_at).toLocaleString('es-PE')+'</p>':'')+'</article>';
}).join('')||'Todavía no tienes matrículas.';}catch(e){$('#enrollments').textContent=e.message;}}
async function showLessons(id,title){const d=await call('/api/enrollments/'+id+'/lessons');$('#learning').classList.remove('hidden');$('#learningTitle').textContent='Aula: '+title;$('#examArea').innerHTML='';$('#lessonList').innerHTML=d.lessons.map(l=>{const valid=/^https?:\/\//i.test(l.content_url||'');return '<article class="course-row"><h3>'+esc(l.position)+'. '+esc(l.title)+'</h3><p>'+esc(l.description||'')+'</p>'+(valid?'<a class="btn" href="'+esc(l.content_url)+'" target="_blank" rel="noopener">Abrir material</a>':'<p class="small">El material será publicado próximamente.</p>')+'</article>';}).join('')||'<p>El aula todavía no tiene lecciones publicadas. Vuelve pronto.</p>';$('#learning').scrollIntoView({behavior:'smooth',block:'start'});}
async function showExam(id){const d=await call('/api/enrollments/'+id+'/exam');$('#learning').classList.remove('hidden');$('#learningTitle').textContent='Evaluación del curso';$('#lessonList').innerHTML='';$('#examArea').innerHTML='<p>Selecciona una respuesta por pregunta. La calificación se expresa sobre 20 y se aprueba con 13.</p><form id="examForm" data-id="'+id+'">'+d.questions.map((q,i)=>'<fieldset class="course-row"><legend><b>'+ (i+1)+'. '+esc(q.prompt)+'</b></legend>'+q.options.map((o,j)=>'<label style="display:block;padding:6px"><input type="radio" name="q_'+q.id+'" value="'+j+'" required> '+esc(o)+'</label>').join('')+'</fieldset>').join('')+'<button class="btn">Enviar evaluación</button></form>';$ ('#learning').scrollIntoView({behavior:'smooth',block:'start'});}
$('#saveApi').onclick=()=>{localStorage.setItem('gp_api',api());$('#apiState').textContent=' Conexión guardada.';loadCourses();loadMine();};
$('#login').onsubmit=async e=>{e.preventDefault();try{const d=await call('/api/auth/login',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});token=d.access_token;localStorage.setItem('gp_token',token);session(d.user);message('Bienvenido al aula.');await loadMine();}catch(x){message(x.message,true);}};
// El registro público está deshabilitado: las credenciales las entrega administración.
$('#logout').onclick=()=>{token='';localStorage.removeItem('gp_token');session(null);loadMine();message('Sesión cerrada.');};
document.addEventListener('click',async e=>{
const enroll=e.target.closest('[data-enroll]'),cert=e.target.closest('[data-cert]'),lessons=e.target.closest('[data-lessons]'),exam=e.target.closest('[data-exam]');
try{
if(enroll){if(!token)throw Error('Inicia sesión antes de solicitar matrícula.');const catalog=await call('/api/courses');const course=catalog.courses.find(x=>x.id===enroll.dataset.enroll);let payment_reference='',payment_notes='';if(course&&Number(course.price_pen)>0){payment_reference=window.prompt('Coordina primero el medio de pago con GEOSPATIAL_PERU por WhatsApp (+51 942 827 023). Después escribe aquí el número de operación o referencia:');if(payment_reference===null)return;if(!payment_reference.trim())throw Error('Escribe la referencia de pago para enviar tu solicitud.');payment_notes='Referencia declarada por el alumno; pendiente de validación administrativa.';}const d=await call('/api/enrollments',{method:'POST',body:JSON.stringify({course_id:enroll.dataset.enroll,payment_reference,payment_notes})});message(d.message);await loadMine();}
if(lessons){const title=lessons.closest('.course-row').querySelector('h3').textContent;await showLessons(lessons.dataset.lessons,title);}
if(exam)await showExam(exam.dataset.exam);
if(cert){const d=await call('/api/certificates/'+cert.dataset.cert);const response=await fetch(api()+d.certificate_pdf_url,{headers:{Authorization:'Bearer '+token}});if(!response.ok){const problem=await response.json().catch(()=>({}));throw Error(problem.error||'No se pudo descargar el certificado.');}const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download='Certificado_GEOSPATIAL_PERU.pdf';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1500);}
}catch(x){message(x.message,true);}
});
document.addEventListener('submit',async e=>{if(e.target.id!=='examForm')return;e.preventDefault();const form=new FormData(e.target),answers={};for(const [key,value] of form.entries()){if(key.startsWith('q_'))answers[key.slice(2)]=Number(value);}try{const result=await call('/api/enrollments/'+e.target.dataset.id+'/exam/submit',{method:'POST',body:JSON.stringify({answers})});message(result.message+' Nota: '+result.score+'/20.');$('#examArea').innerHTML='<div class="notice"><b>Resultado: '+result.score+'/20</b><p>'+esc(result.message)+'</p></div>';await loadMine();}catch(x){message(x.message,true);}});
if(api()){$('#apiState').textContent=' URL configurada.';loadCourses();}
if(token){call('/api/auth/me').then(d=>session(d.user)).catch(()=>{token='';localStorage.removeItem('gp_token');session(null);});loadMine();}
})();