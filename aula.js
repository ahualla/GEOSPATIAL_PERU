(() => {
'use strict';
const $=s=>document.querySelector(s);
let token=localStorage.getItem('gp_token')||'';
const DEFAULT_API='https://geospatial-peru-aula-nnp1.onrender.com';
const apiInput=$('#api');apiInput.value=localStorage.getItem('gp_api')||DEFAULT_API;
const api=()=>apiInput.value.trim().replace(/\/$/,'');
const headers=()=>({'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})});
function resource(url,type){if(!url)return '';const safe=esc(url);if((type||'').startsWith('image/'))return '<img src="'+safe+'" alt="Recurso de evaluación" style="max-width:100%;max-height:360px;border-radius:10px;display:block;margin:10px 0">';if((type||'').startsWith('video/'))return '<video controls preload="metadata" src="'+safe+'" style="max-width:100%;max-height:420px;display:block;margin:10px 0"></video>';return '<p><a class="btn ghost" href="'+safe+'" target="_blank" rel="noopener">Abrir recurso adjunto</a></p>';}
function renderQuestions(qs){return qs.map((q,i)=>'<fieldset class="course-row"><legend><b>'+(i+1)+'. '+esc(q.prompt)+'</b></legend>'+resource(q.media_url,q.media_type)+q.options.map((o,j)=>'<label style="display:block;padding:8px">'+(q.options_media&&q.options_media[j]?resource(q.options_media[j].url,q.options_media[j].type):'')+'<input type="radio" name="q_'+q.id+'" value="'+j+'" required> '+esc(o)+'</label>').join('')+'</fieldset>').join('');}
function message(text,error=false){const el=$('#message');el.textContent=text;el.classList.remove('hidden','error');if(error)el.classList.add('error');}
async function call(path,opts={}){if(!api())throw Error('Primero configura la URL del backend.');const r=await fetch(api()+path,{...opts,headers:{...headers(),...(opts.headers||{})}});const data=await r.json().catch(()=>({}));if(!r.ok)throw Error(data.error||'No se pudo completar la solicitud.');return data;}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function session(user){$('#session').classList.toggle('hidden',!user);$('#welcome').textContent=user?'Sesión iniciada: '+user.name+' ('+user.email+')':'';}
async function loadCourses(){try{
const d=await call('/api/courses');
$('#courses').innerHTML=d.courses.map(c=>{const text='Hola, GEOSPATIAL_PERU. Quiero solicitar mi inscripción al curso "'+c.title+'". ¿Podrían indicarme el proceso de pago y los pasos para habilitarlo en mi cuenta?';return '<article class="course-row" id="course-'+esc(c.id)+'"><h3>'+esc(c.title)+'</h3><p>'+esc(c.description||'')+'</p><p><b>'+(c.price_pen===0?'Gratis':'S/ '+c.price_pen.toFixed(2))+'</b> · '+esc(c.duration||'')+'</p><a class="btn" href="https://wa.me/51942827023?text='+encodeURIComponent(text)+'" target="_blank" rel="noopener">Solicitar inscripción por WhatsApp</a></article>';}).join('')||'<p>No hay cursos publicados.</p>';
const selected=new URLSearchParams(window.location.search).get('course');
if(selected){const card=document.getElementById('course-'+selected);if(card){card.scrollIntoView({behavior:'smooth',block:'center'});card.style.borderColor='#0e9aa7';message('Curso seleccionado. Solicita tu inscripción por WhatsApp; una vez validada tu compra, se habilitará en tu cuenta.');}}
}catch(e){$('#courses').textContent=e.message;}}
async function loadMine(){if(!token){$('#enrollments').textContent='Inicia sesión para consultar tus matrículas.';return;}try{const d=await call('/api/my/enrollments');$('#enrollments').innerHTML=d.enrollments.map(e=>{
const canLearn=['approved','completed','retake_authorized','failed'].includes(e.status);
const canExam=['approved','retake_authorized'].includes(e.status);
return '<article class="course-row"><h3>'+esc(e.course_title)+'</h3><p>Estado: <b>'+esc(e.status)+'</b></p>'+(e.class_average!==null?'<p>Promedio de cuestionarios (75%): '+e.class_average+'/20 · Cuestionarios: '+e.class_quizzes_completed+'/'+e.class_quizzes_required+'</p>':'<p>Cuestionarios de clase: '+e.class_quizzes_completed+'/'+e.class_quizzes_required+'</p>')+(e.best_final_score!==null?'<p>Mejor nota del examen final: '+e.best_final_score+'/20 · Intentos usados: '+e.final_attempts_used+'/2</p>':'')+(e.final_grade!==null?'<p><b>Nota final ponderada: '+e.final_grade+'/20</b></p>':'')+(e.latest_score!==null?'<p>Última nota registrada: '+e.latest_score+'/20</p>':'')+(canLearn?'<button class="btn" data-lessons="'+e.id+'">Entrar al aula</button> ':'')+(canExam?'<button class="btn ghost" data-exam="'+e.id+'">Rendir evaluación</button> ':'')+(e.certificate_available?'<button class="btn" data-cert="'+e.id+'">Obtener certificado PDF</button>':'')+(e.status==='failed'?'<p>Contacta con soporte para solicitar autorización para volver a rendir.</p>':'')+(e.certificate_eligible_at&&!e.certificate_available?'<p>Certificado disponible desde: '+new Date(e.certificate_eligible_at).toLocaleString('es-PE')+'</p>':'')+'</article>';
}).join('')||'Todavía no tienes matrículas.';}catch(e){$('#enrollments').textContent=e.message;}}
async function showLessons(id,title){const d=await call('/api/enrollments/'+id+'/lessons');$('#learning').classList.remove('hidden');$('#learningTitle').textContent='Aula: '+title;$('#examArea').innerHTML='';$('#lessonList').innerHTML=d.lessons.map(l=>{const valid=/^https?:\/\//i.test(l.content_url||''),yt=/^https?:\/\//i.test(l.youtube_url||''),drive=/^https?:\/\//i.test(l.drive_url||'');return '<article class="course-row"><h3>'+esc(l.position)+'. '+esc(l.title)+'</h3><p>'+esc(l.description||'')+'</p><div class="actions">'+(valid?'<a class="btn" href="'+esc(l.content_url)+'" target="_blank" rel="noopener">Material de la clase</a>':'')+(yt?'<a class="btn" href="'+esc(l.youtube_url)+'" target="_blank" rel="noopener">Ver clase en YouTube</a>':'')+(drive?'<a class="btn ghost" href="'+esc(l.drive_url)+'" target="_blank" rel="noopener">Archivos y códigos en Drive</a>':'')+(l.has_quiz?'<button class="btn secondary" data-class-quiz="'+id+'" data-lesson="'+l.id+'">Cuestionario de esta clase</button>':'')+'</div>'+(!valid&&!yt&&!drive?'<p class="small">Los materiales de esta sesión se publicarán próximamente.</p>':'')+'</article>';}).join('')||'<p>El aula todavía no tiene sesiones publicadas.</p>';$('#learning').scrollIntoView({behavior:'smooth',block:'start'});}
async function showClassQuiz(enrollmentId,lessonId){const d=await call('/api/enrollments/'+enrollmentId+'/lessons/'+lessonId+'/quiz');$('#examArea').innerHTML='<h3>Cuestionario de clase</h3>'+(d.attempted?'<div class="notice">Ya enviaste este cuestionario. Nota: '+d.score+'/20. Puedes continuar con las demás clases.</div>':'<p>Este cuestionario tiene una oportunidad. Desaprobarlo no bloquea tu avance.</p><form id="classQuizForm" data-enrollment="'+enrollmentId+'" data-lesson="'+lessonId+'">'+renderQuestions(d.questions)+'<button class="btn">Enviar cuestionario</button></form>');$('#examArea').scrollIntoView({behavior:'smooth',block:'start'});}
async function showExam(id){const d=await call('/api/enrollments/'+id+'/exam');$('#learning').classList.remove('hidden');$('#learningTitle').textContent='Examen final · Ponderación 75% + 25%';$('#lessonList').innerHTML='';$('#examArea').innerHTML='<p>Intentos utilizados: '+d.attempts_used+'/2 · Intentos disponibles: '+d.attempts_remaining+'</p>'+(d.best_final_score!==null?'<p>Tu mejor nota hasta ahora: '+d.best_final_score+'/20</p>':'')+'<p>Promedio de cuestionarios: '+(d.class_average===null?'pendiente':d.class_average+'/20')+' (75%). Examen final (25%). Se conserva la mejor nota de tus dos intentos.</p><form id="examForm" data-id="'+id+'">'+renderQuestions(d.questions)+'<button class="btn" '+(d.attempts_remaining<1?'disabled':'')+'>Enviar examen final</button></form>';$('#learning').scrollIntoView({behavior:'smooth',block:'start'});}

$('#login').onsubmit=async e=>{e.preventDefault();try{const d=await call('/api/auth/login',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});token=d.access_token;localStorage.setItem('gp_token',token);session(d.user);message('Bienvenido al aula.');await loadMine();}catch(x){message(x.message,true);}};
// El registro público está deshabilitado: las credenciales las entrega administración.
$('#logout').onclick=()=>{token='';localStorage.removeItem('gp_token');session(null);loadMine();message('Sesión cerrada.');};
document.addEventListener('click',async e=>{
const cert=e.target.closest('[data-cert]'),lessons=e.target.closest('[data-lessons]'),exam=e.target.closest('[data-exam]'),classQuiz=e.target.closest('[data-class-quiz]');
try{

if(lessons){const title=lessons.closest('.course-row').querySelector('h3').textContent;await showLessons(lessons.dataset.lessons,title);}
if(exam)await showExam(exam.dataset.exam);
if(classQuiz)await showClassQuiz(classQuiz.dataset.classQuiz,classQuiz.dataset.lesson);
if(cert){const d=await call('/api/certificates/'+cert.dataset.cert);const response=await fetch(api()+d.certificate_pdf_url,{headers:{Authorization:'Bearer '+token}});if(!response.ok){const problem=await response.json().catch(()=>({}));throw Error(problem.error||'No se pudo descargar el certificado.');}const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download='Certificado_GEOSPATIAL_PERU.pdf';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1500);}
}catch(x){message(x.message,true);}
});
document.addEventListener('submit',async e=>{
 if(!['examForm','classQuizForm'].includes(e.target.id))return;e.preventDefault();
 const form=new FormData(e.target),answers={};for(const [key,value] of form.entries()){if(key.startsWith('q_'))answers[key.slice(2)]=Number(value);}
 try{
 let result;
 if(e.target.id==='classQuizForm')result=await call('/api/enrollments/'+e.target.dataset.enrollment+'/lessons/'+e.target.dataset.lesson+'/quiz/submit',{method:'POST',body:JSON.stringify({answers})});
 else result=await call('/api/enrollments/'+e.target.dataset.id+'/exam/submit',{method:'POST',body:JSON.stringify({answers})});
 message(result.message+(result.final_grade!==undefined?' Nota final ponderada: '+result.final_grade+'/20.':' Nota: '+result.score+'/20.'));
 $('#examArea').innerHTML='<div class="notice"><b>Resultado: '+result.score+'/20</b><p>'+esc(result.message)+'</p>'+(result.final_grade!==undefined?'<p>Promedio de clase: '+result.class_average+'/20 · Mejor examen final: '+result.best_final_score+'/20 · Nota final: '+result.final_grade+'/20</p>':'')+'</div>';
 await loadMine();
 }catch(x){message(x.message,true);}
});
if(api())loadCourses();
if(token){call('/api/auth/me').then(d=>session(d.user)).catch(()=>{token='';localStorage.removeItem('gp_token');session(null);});loadMine();}
})();