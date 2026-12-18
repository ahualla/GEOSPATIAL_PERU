(() => {
'use strict';
const $=s=>document.querySelector(s);let token=localStorage.getItem('gp_admin_token')||'',base=localStorage.getItem('gp_api')||'https://geospatial-peru-aula-nnp1.onrender.com';
$('#api').value=base;
const headers=()=>({'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})});
function msg(t,err=false){const x=$('#msg');x.textContent=t;x.classList.remove('hidden');x.style.background=err?'#fff0ed':'#e9f5f5';}
async function api(path,opts={}){const root=($('#api').value||base).trim().replace(/\/$/,'');if(!root)throw Error('Ingresa la URL del backend.');const isForm=opts.body instanceof FormData;const auth=token?{Authorization:'Bearer '+token}:{};const r=await fetch(root+path,{...opts,headers:{...(isForm?auth:{'Content-Type':'application/json',...auth}),...(opts.headers||{})}});const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||'Error de solicitud.');return d;}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
async function refresh(){const [stats,enrs,courses,students]=await Promise.all([api('/api/admin/stats'),api('/api/admin/enrollments'),api('/api/courses'),api('/api/admin/students')]);
$('#stats').innerHTML=Object.entries({'Alumnos':stats.students,'Cursos activos':stats.courses,'Pagos pendientes':stats.pending,'Matrículas activas':stats.active,'Desaprobados':stats.failed,'Aprobados':stats.passed}).map(([k,v])=>'<div class="metric"><b>'+v+'</b><span>'+k+'</span></div>').join('');
$('#enrollments').innerHTML=enrs.enrollments.map(e=>'<article class="item"><b>#'+e.id+' · '+esc(e.course_title)+'</b><p>'+esc(e.student_name)+' · '+esc(e.student)+'</p><p>Estado: <b>'+esc(e.status)+'</b></p><p>Cuestionarios: '+e.class_quizzes_completed+'/'+e.class_quizzes_required+' · Promedio: '+(e.class_average===null?'pendiente':e.class_average+'/20')+'</p><p>Examen final: '+(e.best_final_score===null?'pendiente':e.best_final_score+'/20 · intentos '+e.final_attempts_used+'/2')+' · Nota final: '+(e.final_grade===null?'pendiente':e.final_grade+'/20')+'</p><p class="small">Referencia de pago: '+esc(e.payment_reference||'No indicada')+'<br>Notas: '+esc(e.payment_notes||'—')+'</p><div class="actions">'+(e.status==='pending_payment'?'<button class="btn" data-approve="'+e.id+'">Confirmar pago y habilitar</button>':'')+(e.status==='failed'?'<button class="btn secondary" data-retake="'+e.id+'">Autorizar nuevo intento</button>':'')+(['approved','retake_authorized','failed'].includes(e.status)?'<button class="btn secondary" data-disable="'+e.id+'">Deshabilitar acceso</button>':'')+'</div></article>').join('')||'<p>No hay matrículas registradas.</p>';
document.querySelectorAll('.courseOptions').forEach(sel=>sel.innerHTML=courses.courses.map(c=>'<option value="'+esc(c.id)+'">'+esc(c.title)+'</option>').join(''));
if($('#manageStudent')){$('#manageStudent').innerHTML=students.students.map(s=>'<option value="'+s.id+'">'+esc(s.name)+' · '+esc(s.email)+'</option>').join('');renderStudentList(students.students);}
if($('#materialCourse') && $('#materialCourse').value) await loadMaterials();
if($('#quizCourse') && $('#quizCourse').value) await loadQuizEditor();
}
$('#loginForm').onsubmit=async e=>{e.preventDefault();try{base=$('#api').value.trim().replace(/\/$/,'');localStorage.setItem('gp_api',base);const fd=new FormData(e.target);const d=await api('/api/auth/login',{method:'POST',body:JSON.stringify({email:fd.get('email'),password:fd.get('password')})});if(d.user.role!=='admin')throw Error('Esta cuenta no tiene permisos de administración.');token=d.access_token;localStorage.setItem('gp_admin_token',token);$('#loginPanel').classList.add('hidden');$('#dashboard').classList.remove('hidden');await refresh();}catch(x){alert(x.message);}};
$('#logout').onclick=()=>{token='';localStorage.removeItem('gp_admin_token');$('#dashboard').classList.add('hidden');$('#loginPanel').classList.remove('hidden');};
document.addEventListener('click',async e=>{const a=e.target.closest('[data-approve]'),r=e.target.closest('[data-retake]'),d=e.target.closest('[data-disable]');try{if(a){await api('/api/admin/enrollments/'+a.dataset.approve+'/approve',{method:'POST',body:'{}'});msg('Pago validado y acceso habilitado.');await refresh();}if(r){await api('/api/admin/enrollments/'+r.dataset.retake+'/authorize-retake',{method:'POST',body:'{}'});msg('Nuevo intento autorizado.');await refresh();}if(d){if(!confirm('¿Deshabilitar el acceso a este curso? La cuenta y el progreso se conservarán.'))return;await api('/api/admin/enrollments/'+d.dataset.disable+'/disable',{method:'POST',body:'{}'});msg('Acceso deshabilitado.');await refresh();}}catch(x){msg(x.message,true);}});
async function loadMaterials(){const course=$('#materialCourse').value;if(!course){$('#materialsList').textContent='Selecciona un curso.';return;}try{const d=await api('/api/admin/lessons?course_id='+encodeURIComponent(course));$('#materialsList').innerHTML=d.lessons.map(l=>'<article class="item" data-session="'+l.id+'"><h3>Sesión '+l.position+' · '+esc(l.title)+'</h3><div class="field"><label>Título</label><input data-field="title" value="'+esc(l.title)+'" maxlength="180"></div><div class="field"><label>Descripción</label><textarea data-field="description" rows="2">'+esc(l.description||'')+'</textarea></div><div class="field"><label>Número / orden</label><input data-field="position" type="number" min="1" value="'+l.position+'"></div><div class="field"><label>Enlace YouTube</label><input data-field="youtube_url" type="url" value="'+esc(l.youtube_url||'')+'"></div><div class="field"><label>Enlace Google Drive</label><input data-field="drive_url" type="url" value="'+esc(l.drive_url||'')+'"></div><p class="small">PDF: '+(l.content_url?'Adjunto':'No adjunto')+' · '+(l.published?'Publicada':'No publicada')+'</p><div class="field"><label><input data-field="published" type="checkbox" style="width:auto" '+(l.published?'checked':'')+'> Sesión publicada para alumnos</label></div><div class="actions"><button class="btn" type="button" data-save-session="'+l.id+'">Guardar cambios</button><label class="btn secondary" for="replace-'+l.id+'">'+(l.content_url?'Reemplazar PDF':'Subir PDF')+'</label><input id="replace-'+l.id+'" data-replace="'+l.id+'" type="file" accept="application/pdf,.pdf" hidden>'+(l.content_url?'<button class="btn secondary" type="button" data-delete-material="'+l.id+'">Eliminar PDF</button>':'')+'<button class="btn secondary" type="button" data-delete-session="'+l.id+'">Eliminar sesión</button></div></article>').join('')||'<p>Este curso todavía no tiene sesiones. Usa “Nueva lección” para crear la primera.</p>';}catch(x){msg(x.message,true);}}
$('#loadMaterials').onclick=loadMaterials;
$('#materialCourse').addEventListener('change',loadMaterials);
$('#materialsList').addEventListener('click',async e=>{const save=e.target.closest('[data-save-session]'),del=e.target.closest('[data-delete-session]'),pdf=e.target.closest('[data-delete-material]');try{if(save){const card=save.closest('[data-session]'),value=k=>card.querySelector('[data-field="'+k+'"]');await api('/api/admin/lessons/'+save.dataset.saveSession,{method:'PUT',body:JSON.stringify({title:value('title').value,description:value('description').value,position:value('position').value,youtube_url:value('youtube_url').value,drive_url:value('drive_url').value,published:value('published').checked})});msg('Sesión actualizada.');await loadMaterials();}if(pdf){if(!confirm('¿Eliminar el PDF? La sesión se conservará.'))return;await api('/api/admin/lessons/'+pdf.dataset.deleteMaterial+'/material',{method:'DELETE'});msg('PDF eliminado.');await loadMaterials();}if(del){if(!confirm('¿Eliminar esta sesión y su PDF asociado? Esta acción no se puede deshacer.'))return;await api('/api/admin/lessons/'+del.dataset.deleteSession,{method:'DELETE'});msg('Sesión eliminada.');await loadMaterials();}}catch(x){msg(x.message,true);}});
$('#materialsList').addEventListener('change',async e=>{const input=e.target.closest('[data-replace]');if(!input||!input.files.length)return;const id=input.dataset.replace,fd=new FormData();fd.append('material',input.files[0]);try{await api('/api/admin/lessons/'+id+'/material',{method:'PUT',body:fd});msg('PDF guardado correctamente.');await loadMaterials();}catch(x){msg(x.message,true);}finally{input.value='';}});
$('#lessonForm').onsubmit=async e=>{
e.preventDefault();
const form=e.currentTarget,button=form.querySelector('button[type="submit"],button:not([type])'),courseId=form.elements.course_id.value;
if(button){button.disabled=true;button.textContent='Guardando…';}
try{
const fd=new FormData(form);
const result=await api('/api/admin/lessons',{method:'POST',body:fd});
msg(result.uploaded?'Sesión guardada y PDF almacenado correctamente.':'Sesión guardada correctamente. No se adjuntó PDF.');
$('#materialCourse').value=courseId;
form.reset();
const courseSelect=form.elements.course_id;
if(courseSelect)courseSelect.value=courseId;
const position=form.elements.position;
if(position)position.value='1';
await loadMaterials();
}catch(x){msg('No se pudo guardar la sesión: '+x.message,true);}
finally{if(button){button.disabled=false;button.textContent='Guardar lección';}}
};
$('#questionForm').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),opts=f.get('options').split('\n').map(x=>x.trim()).filter(Boolean),correct=Number(f.get('correct_option'))-1;try{await api('/api/admin/questions',{method:'POST',body:JSON.stringify({course_id:f.get('course_id'),prompt:f.get('prompt'),options:opts,correct_option:correct,explanation:f.get('explanation')})});msg('Pregunta guardada.');e.target.reset();}catch(x){msg(x.message,true);}};
async function loadQuizEditor(){
 const course=$('#quizCourse').value;
 if(!course)return;
 const [lessons,questions]=await Promise.all([api('/api/admin/lessons?course_id='+encodeURIComponent(course)),api('/api/admin/questions?course_id='+encodeURIComponent(course))]);
 $('#quizLesson').innerHTML=lessons.lessons.map(x=>'<option value="'+x.id+'">'+x.position+'. '+esc(x.title)+'</option>').join('');
 $('#quizLessonWrap').classList.toggle('hidden',$('#quizType').value==='final');
 $('#questionList').innerHTML=questions.questions.map(q=>'<article class="item"><b>#'+q.id+' · '+(q.exam_type==='class'?'Cuestionario de clase':'Examen final')+'</b><p>'+esc(q.prompt)+'</p><p class="small">'+q.options.length+' alternativas · Correcta: '+(q.correct_option+1)+' · '+(q.published?'Publicado':'Borrador')+' · '+(q.media_url?'Recurso adjunto':'Sin recurso')+'</p><div class="actions"><button class="btn secondary" type="button" data-edit-question="'+q.id+'">Editar</button><label class="btn secondary" for="qmedia-'+q.id+'">Reemplazar adjuntos</label><input id="qmedia-'+q.id+'" data-replace-question-media="'+q.id+'" type="file" accept="image/png,image/jpeg,image/webp,video/mp4,application/pdf,text/plain,.py,.r,.csv" multiple hidden><button class="btn secondary" type="button" data-delete-question="'+q.id+'">Eliminar</button></div></article>').join('')||'<p>No hay preguntas creadas para este curso.</p>';
}
$('#quizCourse').addEventListener('change',loadQuizEditor);
$('#quizType').addEventListener('change',()=>{const isClass=$('#quizType').value==='class';$('#quizLessonWrap').classList.toggle('hidden',!isClass);$('#quizLesson').required=isClass;});
$('#loadQuestions').onclick=loadQuizEditor;
$('#quizQuestionForm').onsubmit=async e=>{
 e.preventDefault();const form=e.currentTarget,fd=new FormData(form);
 fd.set('options',JSON.stringify(String(fd.get('options')).split('\n').map(x=>x.trim()).filter(Boolean)));
 fd.set('correct_option',String(Number(fd.get('correct_option'))-1));
 fd.set('published',form.elements.published.checked?'true':'false');
 if($('#quizType').value==='final')fd.set('lesson_id','');
 try{await api('/api/admin/questions',{method:'POST',body:fd});msg('Pregunta guardada en el editor de evaluaciones.');form.reset();form.elements.position.value='1';form.elements.correct_option.value='1';form.elements.published.checked=true;await loadQuizEditor();}catch(x){msg(x.message,true);}
};
$('#questionList').addEventListener('change',async e=>{
 const input=e.target.closest('[data-replace-question-media]');if(!input||!input.files.length)return;
 const fd=new FormData();fd.append('media',input.files[0]);
 for(let i=1;i<input.files.length;i++)fd.append('option_media',input.files[i]);
 try{await api('/api/admin/questions/'+input.dataset.replaceQuestionMedia,{method:'PUT',body:fd});msg('Adjuntos de la pregunta actualizados.');await loadQuizEditor();}catch(x){msg(x.message,true);}finally{input.value='';}
});
$('#questionList').addEventListener('click',async e=>{
 const edit=e.target.closest('[data-edit-question]'),del=e.target.closest('[data-delete-question]');
 try{
 if(del){if(!confirm('¿Eliminar esta pregunta?'))return;await api('/api/admin/questions/'+del.dataset.deleteQuestion,{method:'DELETE'});msg('Pregunta eliminada.');await loadQuizEditor();}
 if(edit){const id=edit.dataset.editQuestion;const list=await api('/api/admin/questions?course_id='+encodeURIComponent($('#quizCourse').value));const q=list.questions.find(x=>String(x.id)===id);if(!q)return;
 const prompt=window.prompt('Enunciado:',q.prompt);if(prompt===null)return;
 const opts=window.prompt('Alternativas separadas por |:',q.options.join(' | '));if(opts===null)return;
 const answer=window.prompt('Número de respuesta correcta:',String(q.correct_option+1));if(answer===null)return;
 const explanation=window.prompt('Explicación:',q.explanation||'');if(explanation===null)return;
 const position=window.prompt('Orden:',String(q.position));if(position===null)return;
 await api('/api/admin/questions/'+id,{method:'PUT',body:JSON.stringify({prompt,options:opts.split('|').map(x=>x.trim()).filter(Boolean),correct_option:Number(answer)-1,explanation,position,published:q.published})});msg('Pregunta actualizada. Para cambiar su archivo multimedia, crea una nueva versión de la pregunta.');await loadQuizEditor();
 }
 }catch(x){msg(x.message,true);}
});
$('#studentForm').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{const created=await api('/api/admin/students',{method:'POST',body:JSON.stringify({name:f.get('name'),email:f.get('email'),password:f.get('password')})});e.target.reset();await refresh();if(created.student)$('#manageStudent').value=String(created.student.id);msg('Cuenta creada. Ahora habilita los cursos que el alumno haya comprado. Entrega sus credenciales por un canal privado.');}catch(x){msg(x.message,true);}};
function renderStudentList(students){$('#studentList').innerHTML=students.map(s=>'<article class="item"><b>'+esc(s.name)+'</b><p>'+esc(s.email)+'</p><p class="small">Cuenta creada: '+(s.created_at?new Date(s.created_at).toLocaleDateString('es-PE'):'—')+'</p><ul>'+((s.courses||[]).map(c=>'<li>'+esc(c.course_title)+' — <b>'+esc(c.status)+'</b> '+(c.status==='approved'||c.status==='retake_authorized'?'<button class="btn secondary" type="button" data-disable="'+c.enrollment_id+'">Deshabilitar</button>':c.status==='suspended'?'<button class="btn" type="button" data-enable-student="'+s.id+'" data-course="'+esc(c.course_id)+'">Habilitar</button>':'' )+'</li>').join('')||'<li>Sin cursos asignados todavía.</li>')+'</ul></article>').join('')||'<p>Aún no hay alumnos.</p>';}
async function setStudentCourseAccess(userId,courseId,action){await api('/api/admin/students/'+userId+'/courses',{method:'POST',body:JSON.stringify({course_id:courseId,action})});msg(action==='enable'?'Curso habilitado para el alumno.':'Acceso al curso deshabilitado.');await refresh();}
$('#enableCourse').onclick=()=>{if(!$('#manageStudent').value||!$('#manageCourse').value){msg('Selecciona alumno y curso.',true);return;}if(!confirm('Confirma que verificaste el pago o que autorizas el acceso gratuito a este curso. ¿Habilitar ahora?'))return;setStudentCourseAccess($('#manageStudent').value,$('#manageCourse').value,'enable').catch(x=>msg(x.message,true));};
$('#disableCourse').onclick=()=>{const studentId=$('#manageStudent').value,courseId=$('#manageCourse').value;if(!studentId||!courseId){msg('Selecciona alumno y curso.',true);return;}if(!confirm('¿Deshabilitar este curso para el alumno seleccionado?'))return;setStudentCourseAccess(studentId,courseId,'disable').catch(x=>msg(x.message,true));};
$('#reloadStudents').onclick=()=>refresh().catch(x=>msg(x.message,true));
$('#studentList').addEventListener('click',e=>{const b=e.target.closest('[data-enable-student]');if(b)setStudentCourseAccess(b.dataset.enableStudent,b.dataset.course,'enable').catch(x=>msg(x.message,true));});
$('#courseForm').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{await api('/api/admin/courses',{method:'POST',body:JSON.stringify({id:f.get('id'),title:f.get('title'),description:f.get('description'),price_pen:Number(f.get('price_pen')),duration:f.get('duration')})});msg('Curso creado.');e.target.reset();await refresh();}catch(x){msg(x.message,true);}};
if(token){$('#loginPanel').classList.add('hidden');$('#dashboard').classList.remove('hidden');refresh().catch(e=>{msg(e.message,true);});}
})();