import os, sqlite3
from datetime import datetime
from functools import wraps
from flask import Flask,g,render_template,request,redirect,url_for,flash,session,abort
from werkzeug.security import generate_password_hash,check_password_hash
BASE=os.path.abspath(os.path.dirname(__file__)); DB=os.path.join(BASE,'emp.sqlite3')
app=Flask(__name__); app.secret_key=os.environ.get('EMP_SECRET_KEY','replace-this-demo-secret')
SCHEMA='''PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,role TEXT NOT NULL,department TEXT DEFAULT '',status TEXT DEFAULT 'active',created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS courses(id INTEGER PRIMARY KEY,code TEXT UNIQUE NOT NULL,name TEXT NOT NULL,description TEXT DEFAULT '',status TEXT DEFAULT 'active');
CREATE TABLE IF NOT EXISTS examinations(id INTEGER PRIMARY KEY,course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,name TEXT NOT NULL,exam_type TEXT NOT NULL,duration INTEGER NOT NULL,max_marks REAL NOT NULL,slot_start TEXT NOT NULL,slot_end TEXT NOT NULL,booking_start TEXT NOT NULL,booking_end TEXT NOT NULL,status TEXT DEFAULT 'draft',description TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS rubrics(id INTEGER PRIMARY KEY,exam_id INTEGER REFERENCES examinations(id) ON DELETE CASCADE,criterion TEXT NOT NULL,max_marks REAL NOT NULL,weightage REAL DEFAULT 0,description TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS slots(id INTEGER PRIMARY KEY,exam_id INTEGER REFERENCES examinations(id) ON DELETE CASCADE,examiner_id INTEGER REFERENCES users(id),exam_date TEXT NOT NULL,start_time TEXT NOT NULL,end_time TEXT NOT NULL,capacity INTEGER NOT NULL,status TEXT DEFAULT 'available',created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,student_id INTEGER REFERENCES users(id),slot_id INTEGER REFERENCES slots(id),booked_at TEXT NOT NULL,status TEXT DEFAULT 'booked',history TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS evaluations(id INTEGER PRIMARY KEY,booking_id INTEGER UNIQUE REFERENCES bookings(id) ON DELETE CASCADE,examiner_id INTEGER REFERENCES users(id),marks REAL NOT NULL,remarks TEXT DEFAULT '',published INTEGER DEFAULT 0,updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evaluation_scores(id INTEGER PRIMARY KEY,evaluation_id INTEGER NOT NULL REFERENCES evaluations(id) ON DELETE CASCADE,rubric_id INTEGER NOT NULL REFERENCES rubrics(id) ON DELETE CASCADE,marks REAL NOT NULL,UNIQUE(evaluation_id,rubric_id));
CREATE TRIGGER IF NOT EXISTS booking_guard_insert BEFORE INSERT ON bookings WHEN NEW.status='booked' BEGIN SELECT RAISE(ABORT,'slot is full') WHERE (SELECT COUNT(*) FROM bookings WHERE slot_id=NEW.slot_id AND status='booked') >= (SELECT capacity FROM slots WHERE id=NEW.slot_id); SELECT RAISE(ABORT,'duplicate exam booking') WHERE EXISTS(SELECT 1 FROM bookings b JOIN slots old ON old.id=b.slot_id JOIN slots new ON new.id=NEW.slot_id WHERE b.student_id=NEW.student_id AND old.exam_id=new.exam_id AND b.status='booked'); END;
CREATE TRIGGER IF NOT EXISTS booking_guard_update BEFORE UPDATE OF slot_id,status ON bookings WHEN NEW.status='booked' BEGIN SELECT RAISE(ABORT,'slot is full') WHERE (SELECT COUNT(*) FROM bookings WHERE slot_id=NEW.slot_id AND status='booked' AND id<>NEW.id) >= (SELECT capacity FROM slots WHERE id=NEW.slot_id); SELECT RAISE(ABORT,'duplicate exam booking') WHERE EXISTS(SELECT 1 FROM bookings b JOIN slots old ON old.id=b.slot_id JOIN slots new ON new.id=NEW.slot_id WHERE b.student_id=NEW.student_id AND old.exam_id=new.exam_id AND b.status='booked' AND b.id<>NEW.id); END;
CREATE TRIGGER IF NOT EXISTS booking_fill_slot AFTER INSERT ON bookings WHEN NEW.status='booked' BEGIN UPDATE slots SET status='full' WHERE id=NEW.slot_id AND (SELECT COUNT(*) FROM bookings WHERE slot_id=NEW.slot_id AND status='booked') >= capacity; END;
CREATE TRIGGER IF NOT EXISTS booking_reopen_slots AFTER UPDATE OF slot_id,status ON bookings BEGIN UPDATE slots SET status=CASE WHEN (SELECT COUNT(*) FROM bookings WHERE slot_id=OLD.slot_id AND status='booked')<capacity THEN 'available' ELSE 'full' END WHERE id=OLD.slot_id; UPDATE slots SET status=CASE WHEN (SELECT COUNT(*) FROM bookings WHERE slot_id=NEW.slot_id AND status='booked')<capacity THEN 'available' ELSE 'full' END WHERE id=NEW.slot_id; END;'''
def conn():
 if 'db' not in g:
  g.db=sqlite3.connect(DB); g.db.row_factory=sqlite3.Row; g.db.execute('PRAGMA foreign_keys=ON')
 return g.db
@app.teardown_appcontext
def close(_=None):
 d=g.pop('db',None)
 if d:d.close()
def init():
 c=sqlite3.connect(DB); c.executescript(SCHEMA); c.execute("update slots set status=case when (select count(*) from bookings where slot_id=slots.id and status='booked')>=capacity then 'full' else 'available' end")
 if not c.execute("select 1 from users where role='admin'").fetchone(): c.execute('insert into users(name,email,password_hash,role,department,status,created_at) values(?,?,?,?,?,?,?)',('Portal Administrator','admin@emp.local',generate_password_hash('Admin123!'),'admin','Administration','active',datetime.now().isoformat(timespec='minutes')))
 c.commit(); c.close()
@app.before_request
def setup():init()
@app.context_processor
def shared():return {'current_user':conn().execute('select * from users where id=?',(session.get('uid'),)).fetchone() if session.get('uid') else None}
def role(*allowed):
 def deco(fn):
  @wraps(fn)
  def inner(*a,**k):
   u=conn().execute('select * from users where id=?',(session.get('uid'),)).fetchone()
   if not u:return redirect(url_for('login'))
   if u['role'] not in allowed:abort(403)
   if u['status']!='active':session.clear();flash('Account awaiting approval or inactive.','warning');return redirect(url_for('login'))
   return fn(*a,**k)
  return inner
 return deco
def stamp():return datetime.now().isoformat(timespec='minutes')
def state(e):
 if e['status'] in ('draft','closed','completed'):return e['status']
 t=datetime.now()
 if t<datetime.fromisoformat(e['slot_start']):return 'draft'
 if t<=datetime.fromisoformat(e['slot_end']):return 'slot_creation'
 if t<datetime.fromisoformat(e['booking_start']):return 'closed'
 if t<=datetime.fromisoformat(e['booking_end']):return 'booking_open'
 return 'closed'
def home():
 u=conn().execute('select role from users where id=?',(session['uid'],)).fetchone()
 return redirect(url_for({'admin':'admin','examiner':'examiner','student':'student'}[u['role']]))
@app.route('/')
def index():return home() if session.get('uid') else redirect(url_for('login'))
@app.route('/register/<who>',methods=['GET','POST'])
def register(who):
 if who not in ('student','examiner'):abort(404)
 if request.method=='POST':
  f=request.form
  if not f.get('name','').strip() or len(f.get('password',''))<8:flash('Name is required; password must have at least 8 characters.','danger')
  else:
   try:
    conn().execute('insert into users(name,email,password_hash,role,department,status,created_at) values(?,?,?,?,?,?,?)',(f['name'].strip(),f['email'].strip().lower(),generate_password_hash(f['password']),who,f.get('department','').strip(),'pending' if who=='examiner' else 'active',stamp()));conn().commit();flash('Registration complete. You can sign in.' if who=='student' else 'Account created. Examiner access requires admin approval.','success');return redirect(url_for('login'))
   except sqlite3.IntegrityError:flash('Email already registered.','danger')
 return render_template('register.html',who=who)
@app.route('/login',methods=['GET','POST'])
def login():
 if request.method=='POST':
  u=conn().execute('select * from users where email=?',(request.form.get('email','').lower().strip(),)).fetchone()
  if u and check_password_hash(u['password_hash'],request.form.get('password','')) and u['status']=='active':session['uid']=u['id'];return home()
  flash('Credentials invalid, account pending approval, or account inactive.','danger')
 return render_template('login.html')
@app.route('/logout')
def logout():session.clear();return redirect(url_for('login'))
@app.route('/admin')
@role('admin')
def admin():
 d=conn();stats={k:d.execute(q).fetchone()[0] for k,q in {'courses':'select count(*) from courses','exams':'select count(*) from examinations', 'examiners':"select count(*) from users where role='examiner'",'students':"select count(*) from users where role='student'",'slots':'select count(*) from slots','bookings':"select count(*) from bookings where status='booked'"}.items()}
 courses=d.execute('select * from courses order by code').fetchall();exams=d.execute('select e.*,c.code from examinations e join courses c on c.id=e.course_id order by e.id desc').fetchall();examiners=d.execute("select * from users where role='examiner' order by name").fetchall();slots=d.execute('select s.*,e.name exam_name,u.name examiner_name,(select count(*) from bookings b where b.slot_id=s.id and b.status="booked") booked from slots s join examinations e on e.id=s.exam_id join users u on u.id=s.examiner_id order by s.exam_date,s.start_time').fetchall();bookings=d.execute('select b.*,st.name student,st.id student_id,e.id exam_id,e.name exam_name,s.exam_date,s.start_time,s.id slot_id,u.name examiner from bookings b join users st on st.id=b.student_id join slots s on s.id=b.slot_id join examinations e on e.id=s.exam_id join users u on u.id=s.examiner_id order by b.id desc').fetchall();students=d.execute("select * from users where role='student' order by name").fetchall();q=request.args.get('q','').strip().lower()
 if q:
  matches=lambda *v:any(q in str(x).lower() for x in v)
  courses=[x for x in courses if matches(x['id'],x['code'],x['name'])];exams=[x for x in exams if matches(x['id'],x['name'],x['code'],x['exam_type'])];examiners=[x for x in examiners if matches(x['id'],x['name'],x['email'])];slots=[x for x in slots if matches(x['id'],x['exam_name'],x['examiner_name'],x['exam_date'])];bookings=[x for x in bookings if matches(x['id'],x['student_id'],x['student'],x['exam_id'],x['exam_name'],x['examiner'],x['slot_id'])];students=[x for x in students if matches(x['id'],x['name'],x['email'])]
 return render_template('admin.html',stats=stats,courses=courses,exams=exams,examiners=examiners,slots=slots,bookings=bookings,students=students,q=q,active_examiners=d.execute("select * from users where role='examiner' and status='active' order by name").fetchall())
@app.route('/admin/course',methods=['POST'])
@role('admin')
def course():
 f=request.form; d=conn()
 try:
  if f.get('id'):d.execute('update courses set code=?,name=?,description=?,status=? where id=?',(f['code'].upper(),f['name'],f.get('description',''),f.get('status','active'),f['id']))
  else:d.execute('insert into courses(code,name,description,status) values(?,?,?,?)',(f['code'].upper(),f['name'],f.get('description',''),f.get('status','active')))
  d.commit();flash('Course saved.','success')
 except sqlite3.IntegrityError:flash('Course code must be unique.','danger')
 return redirect(url_for('admin'))
@app.route('/admin/course/<int:id>/delete',methods=['POST'])
@role('admin')
def course_del(id):
 try:conn().execute('delete from courses where id=?',(id,));conn().commit();flash('Course deleted.','success')
 except sqlite3.IntegrityError:flash('Course has linked records.','warning')
 return redirect(url_for('admin'))
@app.route('/admin/exam',methods=['POST'])
@role('admin')
def exam():
 f=request.form;v=(f['course_id'],f['name'],f['exam_type'],int(f['duration']),float(f['max_marks']),f['slot_start'],f['slot_end'],f['booking_start'],f['booking_end'],f.get('status','draft'),f.get('description',''))
 if v[5]>v[6] or v[7]>v[8] or v[7]<v[6]:flash('Booking must open after slot creation closes, and each end must follow its start.','danger')
 else:
  d=conn()
  if f.get('id'):d.execute('update examinations set course_id=?,name=?,exam_type=?,duration=?,max_marks=?,slot_start=?,slot_end=?,booking_start=?,booking_end=?,status=?,description=? where id=?',(*v,f['id']))
  else:d.execute('insert into examinations(course_id,name,exam_type,duration,max_marks,slot_start,slot_end,booking_start,booking_end,status,description) values(?,?,?,?,?,?,?,?,?,?,?)',v)
  d.commit();flash('Examination saved.','success')
 return redirect(url_for('admin'))
@app.route('/admin/exam/<int:id>/delete',methods=['POST'])
@role('admin')
def exam_del(id):
 try:conn().execute('delete from examinations where id=?',(id,));conn().commit();flash('Examination deleted.','success')
 except sqlite3.IntegrityError:flash('Examination has linked records.','warning')
 return redirect(url_for('admin'))
@app.route('/admin/rubric/<int:id>',methods=['GET','POST'])
@role('admin')
def rubric(id):
 if request.method=='POST':
  f=request.form;conn().execute('insert into rubrics(exam_id,criterion,max_marks,weightage,description) values(?,?,?,?,?)',(id,f['criterion'],float(f['max_marks']),float(f.get('weightage') or 0),f.get('description','')));conn().commit();flash('Rubric criterion saved.','success')
 return render_template('rubric.html',exam=conn().execute('select * from examinations where id=?',(id,)).fetchone(),items=conn().execute('select * from rubrics where exam_id=?',(id,)).fetchall())
@app.route('/admin/rubric/<int:id>/delete',methods=['POST'])
@role('admin')
def rubric_del(id):conn().execute('delete from rubrics where id=?',(id,));conn().commit();return redirect(request.referrer or url_for('admin'))
@app.route('/admin/examiner/<int:id>/<action>',methods=['POST'])
@role('admin')
def examiner_action(id,action):
 if action not in ('approve','activate','deactivate'):abort(404)
 conn().execute('update users set status=? where id=? and role="examiner"',('inactive' if action=='deactivate' else 'active',id));conn().commit();flash('Examiner updated.','success');return redirect(url_for('admin'))
@app.route('/examiner')
@role('examiner')
def examiner():
 d=conn();uid=session['uid'];exams=d.execute('select distinct e.*,c.code from examinations e join courses c on c.id=e.course_id join slots s on s.exam_id=e.id where s.examiner_id=?',(uid,)).fetchall();slots=d.execute('select s.*,e.name exam_name,e.booking_start,(select count(*) from bookings b where b.slot_id=s.id and b.status="booked") booked from slots s join examinations e on e.id=s.exam_id where s.examiner_id=?',(uid,)).fetchall();roster=d.execute('select b.id bid,st.name student,st.email,e.id exam_id,e.name exam_name,s.exam_date,s.start_time,ev.marks,ev.remarks,ev.published,e.max_marks from bookings b join users st on st.id=b.student_id join slots s on s.id=b.slot_id join examinations e on e.id=s.exam_id left join evaluations ev on ev.booking_id=b.id where s.examiner_id=? and b.status="booked"',(uid,)).fetchall();open_exams=[e for e in d.execute('select * from examinations').fetchall() if state(e)=='slot_creation'];rubrics={e['id']:d.execute('select * from rubrics where exam_id=? order by id',(e['id'],)).fetchall() for e in d.execute('select distinct e.id from examinations e join slots s on s.exam_id=e.id where s.examiner_id=?',(uid,)).fetchall()};return render_template('examiner.html',exams=exams,slots=slots,roster=roster,open_exams=open_exams,rubrics=rubrics)
@app.route('/examiner/slot',methods=['POST'])
@role('examiner')
def slot_create():
 f=request.form;e=conn().execute('select * from examinations where id=?',(f['exam_id'],)).fetchone()
 if not e or state(e)!='slot_creation':flash('Slot creation period is closed.','danger')
 elif int(f['capacity'])<1 or f['end_time']<=f['start_time']:flash('Check capacity and time range.','danger')
 else:conn().execute('insert into slots(exam_id,examiner_id,exam_date,start_time,end_time,capacity,created_at) values(?,?,?,?,?,?,?)',(e['id'],session['uid'],f['exam_date'],f['start_time'],f['end_time'],int(f['capacity']),stamp()));conn().commit();flash('Slot created.','success')
 return redirect(url_for('examiner'))
@app.route('/examiner/slot/<int:id>/edit',methods=['POST'])
@role('examiner')
def slot_edit(id):
 d=conn();f=request.form;s=d.execute('select s.*,e.booking_start from slots s join examinations e on e.id=s.exam_id where s.id=? and s.examiner_id=?',(id,session['uid'])).fetchone()
 if not s or datetime.fromisoformat(s['booking_start'])<=datetime.now() or d.execute('select 1 from bookings where slot_id=?',(id,)).fetchone():flash('Slots can only be edited before booking opens and before any booking.','warning')
 elif int(f['capacity'])<1 or f['end_time']<=f['start_time']:flash('Check capacity and time range.','danger')
 else:d.execute('update slots set exam_date=?,start_time=?,end_time=?,capacity=? where id=?',(f['exam_date'],f['start_time'],f['end_time'],int(f['capacity']),id));d.commit();flash('Slot updated.','success')
 return redirect(url_for('examiner'))
@app.route('/examiner/slot/<int:id>/delete',methods=['POST'])
@role('examiner')
def slot_del(id):
 s=conn().execute('select s.*,e.booking_start from slots s join examinations e on e.id=s.exam_id where s.id=? and s.examiner_id=?',(id,session['uid'])).fetchone()
 if s and datetime.fromisoformat(s['booking_start'])>datetime.now() and not conn().execute('select 1 from bookings where slot_id=?',(id,)).fetchone():conn().execute('delete from slots where id=?',(id,));conn().commit();flash('Slot deleted.','success')
 else:flash('Slot cannot be removed after booking opens or a booking exists.','warning')
 return redirect(url_for('examiner'))
@app.route('/admin/slot/<int:id>/assign',methods=['POST'])
@role('admin')
def assign_slot_examiner(id):
 d=conn();u=d.execute("select id from users where id=? and role='examiner' and status='active'",(request.form.get('examiner_id'),)).fetchone()
 if not u:flash('Choose an active examiner.','danger')
 else:d.execute('update slots set examiner_id=? where id=?',(u['id'],id));d.commit();flash('Slot examiner reassigned.','success')
 return redirect(url_for('admin'))
@app.route('/examiner/evaluate/<int:id>',methods=['POST'])
@role('examiner')
def evaluate(id):
 d=conn();b=d.execute('select b.*,s.exam_id,e.max_marks from bookings b join slots s on s.id=b.slot_id join examinations e on e.id=s.exam_id where b.id=? and s.examiner_id=? and b.status="booked"',(id,session['uid'])).fetchone()
 if not b:abort(404)
 criteria=d.execute('select * from rubrics where exam_id=? order by id',(b['exam_id'],)).fetchall();scores=[]
 if criteria:
  try:
   for c in criteria:
    mark=float(request.form.get('score_'+str(c['id']),' -1'))
    if mark<0 or mark>c['max_marks']:raise ValueError('Each rubric score must be within its criterion limit.')
    scores.append((c['id'],mark))
   m=sum(x[1] for x in scores)
  except ValueError as err:flash(str(err),'danger');return redirect(url_for('examiner'))
 else:
  try:m=float(request.form['marks'])
  except (ValueError,KeyError):flash('Enter a valid mark.','danger');return redirect(url_for('examiner'))
 if m<0 or m>b['max_marks']:flash('Total marks exceed the exam limit.','danger')
 else:
  d.execute('insert into evaluations(booking_id,examiner_id,marks,remarks,published,updated_at) values(?,?,?,?,?,?) on conflict(booking_id) do update set examiner_id=excluded.examiner_id,marks=excluded.marks,remarks=excluded.remarks,published=excluded.published,updated_at=excluded.updated_at',(id,session['uid'],m,request.form.get('remarks',''),int('published' in request.form),stamp()));ev=d.execute('select id from evaluations where booking_id=?',(id,)).fetchone()['id'];d.execute('delete from evaluation_scores where evaluation_id=?',(ev,));d.executemany('insert into evaluation_scores(evaluation_id,rubric_id,marks) values(?,?,?)',[(ev,rid,mark) for rid,mark in scores]);d.commit();flash('Evaluation saved against rubric.' if criteria else 'Evaluation saved.','success')
 return redirect(url_for('examiner'))
@app.route('/student')
@role('student')
def student():
 d=conn();uid=session['uid'];exams=d.execute('select e.*,c.code from examinations e join courses c on c.id=e.course_id order by e.name').fetchall();q=request.args.get('q','').lower().strip();exams=[e for e in exams if q in (e['name']+' '+e['code']+' '+e['exam_type']).lower()];slots=d.execute('select s.*,e.name exam_name,e.booking_start,e.booking_end,u.name examiner,(select count(*) from bookings b where b.slot_id=s.id and b.status="booked") booked from slots s join examinations e on e.id=s.exam_id join users u on u.id=s.examiner_id where s.status="available"').fetchall();bookings=d.execute('select b.*,e.name exam_name,c.code,s.exam_date,s.start_time,s.end_time,u.name examiner,ev.marks,ev.remarks,ev.published from bookings b join slots s on s.id=b.slot_id join examinations e on e.id=s.exam_id join courses c on c.id=e.course_id join users u on u.id=s.examiner_id left join evaluations ev on ev.booking_id=b.id where b.student_id=? order by b.id desc',(uid,)).fetchall();return render_template('student.html',exams=exams,slots=slots,bookings=bookings,q=q)
@app.route('/student/book/<int:id>',methods=['POST'])
@role('student')
def book(id):
 d=conn();s=d.execute('select s.*,e.id eid,e.booking_start,e.booking_end from slots s join examinations e on e.id=s.exam_id where s.id=? and s.status="available"',(id,)).fetchone()
 if not s or not(datetime.fromisoformat(s['booking_start'])<=datetime.now()<=datetime.fromisoformat(s['booking_end'])):flash('Booking is closed.','danger')
 elif d.execute('select count(*) from bookings where slot_id=? and status="booked"',(id,)).fetchone()[0]>=s['capacity']:flash('Slot is full.','danger')
 elif d.execute('select 1 from bookings b join slots x on x.id=b.slot_id where b.student_id=? and x.exam_id=? and b.status="booked"',(session['uid'],s['eid'])).fetchone():flash('Only one active booking per examination is allowed.','warning')
 else:
  try:d.execute('insert into bookings(student_id,slot_id,booked_at,history) values(?,?,?,?)',(session['uid'],id,stamp(),'Booked'));d.commit();flash('Slot booked.','success')
  except sqlite3.IntegrityError:d.rollback();flash('Slot filled or duplicate booking detected; choose another slot.','warning')
 return redirect(url_for('student'))
@app.route('/student/cancel/<int:id>',methods=['POST'])
@role('student')
def cancel(id):
 b=conn().execute('select b.*,e.booking_end from bookings b join slots s on s.id=b.slot_id join examinations e on e.id=s.exam_id where b.id=? and b.student_id=?',(id,session['uid'])).fetchone()
 if b and b['status']=='booked' and datetime.now()<=datetime.fromisoformat(b['booking_end']):conn().execute('update bookings set status="cancelled",history=coalesce(history,"") || ? where id=?',(f' Cancelled {stamp()}',id));conn().commit();flash('Booking cancelled.','success')
 else:flash('Cancellation deadline passed.','warning')
 return redirect(url_for('student'))
@app.route('/admin/booking/<int:id>/reschedule',methods=['POST'])
@role('admin')
def reschedule(id):
 d=conn();b=d.execute('select * from bookings where id=?',(id,)).fetchone();s=d.execute('select * from slots where id=?',(request.form.get('slot_id'),)).fetchone()
 if not b or not s or b['status']!='booked':flash('Invalid booking or slot.','danger')
 elif s['exam_id']!=d.execute('select exam_id from slots where id=?',(b['slot_id'],)).fetchone()['exam_id']:flash('Rescheduling must keep the booking in the same examination.','danger')
 elif d.execute('select count(*) from bookings where slot_id=? and status="booked"',(s['id'],)).fetchone()[0]>=s['capacity']:flash('Target slot is full.','danger')
 elif d.execute('select 1 from bookings b join slots s on s.id=b.slot_id where b.student_id=? and s.exam_id=? and b.id<>? and b.status="booked"',(b['student_id'],s['exam_id'],id)).fetchone():flash('Student already has a booking for this exam.','danger')
 else:d.execute('update bookings set slot_id=?,history=coalesce(history,"") || ? where id=?',(s['id'],f' Rescheduled {stamp()}',id));d.commit();flash('Booking rescheduled.','success')
 return redirect(url_for('admin'))
@app.route('/profile',methods=['POST'])
@role('student','examiner')
def profile():conn().execute('update users set name=?,department=? where id=?',(request.form['name'],request.form.get('department',''),session['uid']));conn().commit();flash('Profile updated.','success');return home()
@app.errorhandler(403)
def forbidden(_):return render_template('error.html',code=403,message='You do not have access.'),403
if __name__=='__main__':app.run(debug=True)
