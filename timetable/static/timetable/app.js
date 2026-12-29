import {$, esc, option, btn, field, weekdays, format, minutes, periods, color, modal, close} from "./ui.js";

let state;
let academicYear, term, branch, year, sectionId;
let mode = "make";
let armed = null;
let selection = new Set();
let selecting = false;
let busy = false;
let paintToken = 0;
let lookupToken = 0;
let statusTimer;
let gridScroll = 0;
try {
    ({academicYear, term, branch, year, sectionId, mode = "make"} = JSON.parse(sessionStorage.getItem("timetable-scope") || "{}"));
    if (!["edit", "make"].includes(mode)) mode = "make";
} catch {
    mode = "make";
}
const draft = () => state.draft;
const get = (table, id) => draft()[table].find((row) => row.id === id);
const section = () => get("sections", sectionId);
const roster = () => draft().assignments.filter((a) => a.section_id === sectionId);
const currentSessions = () => draft().sessions.filter((s) => s.section_id === sectionId);
const teachers = () => draft().teachers;
const branchName = () => get("branches", branch)?.name;
const yearName = () => get("groups", year)?.year;
const csrf = () => $("signout").querySelector("[name=csrfmiddlewaretoken]").value;

async function api(path, data) {
    const options = data ? {
        method:"POST", headers:{"Content-Type":"application/json", "X-CSRFToken":csrf()},
        body:JSON.stringify(data),
    } : {};
    const response = await fetch(`/api/${path}/`, options);
    let body;
    try {
        body = await response.json();
    } catch {
        throw new Error("The server could not handle this request.");
    }
    return body;
}

function status(message) {
    const bar = $("status");
    bar.textContent = message;
    bar.hidden = false;
    clearTimeout(statusTimer);
    statusTimer = setTimeout(() => bar.hidden = true, 6500);
}

function resetPlacement() {
    lookupToken++;
    armed = null;
    selection.clear();
    selecting = false;
    gridScroll = 0;
    hidePopup();
}

function showState(next, result = {}) {
    state = next;
    if (result.academic_year || result.term || result.branch || result.group || result.section) {
        resetPlacement();
        sectionId = result.section;
        year = get("sections", sectionId)?.group_id || result.group;
        branch = get("groups", year)?.branch_id || result.branch;
        term = get("branches", branch)?.term_id || result.term;
        academicYear = get("terms", term)?.academic_year_id || result.academic_year;
    }
    render();
}

async function write(action, data = {}, anchor = null) {
    if (busy) return;
    busy = true;
    let payload;
    try {
        payload = await api("write", {revision:state.revision, action, ...data});
    } catch (error) {
        status(error.message);
        return;
    } finally {
        busy = false;
    }
    if (payload.code === "stale") {
        close();
        resetPlacement();
        showState(payload.state);
        status(payload.message);
        return;
    }
    if (payload.kind || payload.code) {
        if (anchor?.isConnected) {
            showPopup(anchor, payload.message, payload.kind === "warning"
                ? () => write(action, {...data, override:true}, anchor) : null);
        } else if (!anchor && $("dialog").open) {
            throw new Error(payload.message);
        } else if (payload.code === "room_collision") {
            modal("Room timing clash", `<p>${esc(payload.message)}</p>`);
        } else {
            status(payload.message);
        }
        return;
    }
    const result = payload.result || {};
    if (result.preview) {
        const items = result.affected || [];
        modal("Confirm change", `<p>${esc(result.message)}</p>${items.length
            ? `<ul>${items.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : ""}`,
        () => write(action, {...data, confirm:true}), "Confirm");
        return;
    }
    close();
    hidePopup();
    selection.clear();
    if (["place", "clear", "undo", "restore"].includes(action)) armed = null;
    showState(payload.state, result);
    if (action === "auto") {
        const unmet = result.unmet.map((s) => `${s.teacher} (${s.remaining})`);
        status(`Placed ${result.placed} lecture(s).${unmet.length ? ` Unmet demand: ${unmet.join(", ")}.` : ""}`);
    } else if (result.published) {
        status("Published. The public class, teacher and master links now show this revision.");
    } else {
        const messages = {undo:"Undone.", restore:"Backup restored.", settings:result.displaced
            ? `Settings saved. ${result.displaced} session(s) displaced.` : "Settings saved."};
        status(messages[action] || "Draft saved.");
    }
}

function populate(id, rows, selected, empty = "None") {
    $(id).innerHTML = rows.length ? rows.map(([key, label]) => option(key, label, selected)).join("")
        : option("", empty, "");
    $(id).disabled = !rows.length;
}

function selectScope(id, rows, current, empty, {label = "name", ready = new Set()} = {}) {
    const sorted = [...rows].sort((a,b) => a[label].localeCompare(b[label], undefined, {numeric:true}));
    const next = sorted.some((row) => row.id === current) ? current
        : (sorted.find((row) => ready.has(row.id)) || sorted[0])?.id;
    populate(id, sorted.map((row) => [row.id,row[label]]), next, empty);
    return next;
}

function renderScope() {
    // Restore the semester saved by older versions of the workspace, when it still exists.
    academicYear ??= get("terms", term)?.academic_year_id;
    const populatedYears = new Set(draft().sections.map((s) => s.group_id));
    const populatedBranches = new Set(draft().groups.filter((g) => populatedYears.has(g.id)).map((g) => g.branch_id));
    const populatedSemesters = new Set(draft().branches.filter((b) => populatedBranches.has(b.id)).map((b) => b.term_id));
    const populatedAcademicYears = new Set(draft().terms.filter((t) => populatedSemesters.has(t.id)).map((t) => t.academic_year_id));
    academicYear = selectScope("academic-year", draft().academic_years, academicYear, "No academic years",
        {ready:populatedAcademicYears});
    term = selectScope("term", draft().terms.filter((t) => t.academic_year_id === academicYear), term, "No semesters",
        {ready:populatedSemesters});
    branch = selectScope("branch", draft().branches.filter((b) => b.term_id === term), branch, "No branches",
        {ready:populatedBranches});
    year = selectScope("year", draft().groups.filter((g) => g.branch_id === branch), year, "No years",
        {label:"year",ready:populatedYears});
    sectionId = selectScope("section", draft().sections.filter((s) => s.group_id === year), sectionId, "No classes");
    try {
        sessionStorage.setItem("timetable-scope", JSON.stringify({academicYear,term,branch,year,sectionId,mode}));
    } catch {
        // Scope preferences are optional.
    }
    const publication = state.publications[term];
    $("revision").textContent = `Draft revision ${state.revision} · ${publication ? "Publication available" : "Unpublished"}`;
    $("publish").disabled = !term;
    $("undo").disabled = !state.undo;
    $("add-teacher").disabled = $("import-teacher").disabled = !sectionId;
    $("edit").classList.toggle("on", mode === "edit");
    $("make").classList.toggle("on", mode === "make");
    $("edit").setAttribute("aria-pressed", mode === "edit");
    $("make").setAttribute("aria-pressed", mode === "make");
}

function renderRoster() {
    const query = $("teacher-search").value.toLowerCase().trim();
    const rows = roster().map((a) => [a, get("teachers", a.teacher_id)]).sort(([,a],[,b]) => a.number - b.number);
    const found = rows.filter(([a,t]) => `${t.number} ${t.name} ${t.department} ${a.subject}`.toLowerCase().includes(query));
    $("roster-list").innerHTML = found.map(([a,t]) => `<div class="t ${armed?.assignment === a.id ? "armed" : ""}"
        draggable="${mode === "make"}" data-teacher-chip="${esc(a.id)}" style="border-left:5px solid hsl(${color(t.id)} 50% 52%)">
        <span class="n">#${t.number}</span>
        <button type="button" class="teacher-select" data-action="arm" data-id="${esc(a.id)}" aria-pressed="${armed?.assignment === a.id}">
          <b>${esc(t.name)}</b><small>${esc(a.subject || t.department)}</small>
        </button>
        ${btn("teacher-view","▦",`class="ic" data-id="${esc(t.id)}" title="Teacher timetable" aria-label="Teacher timetable"`)}
        ${btn("assignment","✎",`class="ic" data-id="${esc(a.id)}" title="Edit assignment" aria-label="Edit assignment"`)}
        </div>`).join("") || `<p class="hint">${query ? "No matching teachers." : "Add or import teachers into this class."}</p>`;
}

function settingsCard(row) {
    const g = row.settings;
    const inputs = [
        ["periods","Periods per day","number",1,16],
        ["dur","Minutes per period","number",5,240], ["gap","Gap between periods","number",0,120],
        ["lunchAfter","Lunch after period (0 = off)","number",0,16], ["lunchMins","Lunch duration (min)","number",0,180],
    ];
    return `<section class="card editor-card"><form id="settings-form">
      <h2>Editor · Day structure</h2>
      <fieldset class="days"><legend>Working days</legend>
      ${weekdays.map((day,i) => `<label><input name="days" type="checkbox" value="${i}" ${g.days.includes(i) ? "checked" : ""}>${day}</label>`).join("")}
      </fieldset>
      <div class="row2">${field("start","First period starts",format(minutes(g.start)),"text",
        'required placeholder="9:00 AM" title="Enter a time such as 9:00 AM"')}
        ${inputs.map(([k,l,t,min,max]) => field(k,l,g[k],t,`required min="${min}" max="${max}"`)).join("")}</div>
      <div class="editor-actions"><button type="submit" class="pri">Save settings</button>
      ${btn("rename","Rename")}${btn("duplicate","Duplicate class")}${btn("copy-settings","Copy settings to semester")}
      ${btn("delete-section","Delete class",'class="dng"')}</div>
    </form>
    <form id="home-room-form" class="home-room-form">
      ${roomNumberField("Home room", get("rooms",row.home_room_id)?.name, "Room number")}
      <button type="submit">Save home room</button>
      <p class="hint">Lectures use this room unless you set a different room for that lecture.</p>
    </form></section>`;
}

function slotMarkup(day, period, col, gridRow, session) {
    const a = session && get("assignments", session.assignment_id);
    const teacher = a && get("teachers", a.teacher_id);
    const lab = session?.span > 1;
    const subject = session?.subject || a?.subject;
    const name = teacher?.name;
    const roomName = teacher && get("rooms", session.room_id || section()?.home_room_id)?.name;
    const active = selection.has(`${day}-${period}`);
    const title = name ? subject || name : lab ? "Merged block" : "";
    const details = name && subject ? name : "";
    return `<div class="slot ${a ? "full" : lab ? "lab-empty" : ""} ${active ? "selected" : ""}"
        tabindex="0" role="button" aria-label="${esc(`${weekdays[day]} P${period+1} ${title || "Empty"}`)}"
        data-d="${day}" data-p="${period}" data-session="${esc(session?.id)}" data-span="${session?.span || 1}"
        draggable="${Boolean(a && mode === "make")}"
        style="grid-column:${col}/span ${session?.span || 1};grid-row:${gridRow};${a ? `background-color:hsl(${color(teacher.id)} 55% 88%);border-color:hsl(${color(teacher.id)} 36% 55%)` : ""}">
        ${title ? `<b class="slot-title">${esc(title)}</b>` : ""}${details ? `<span>${esc(details)}</span>` : ""}
        ${roomName ? `<i class="room-line">${esc(roomName)}</i>` : ""}
        ${a && mode === "make" ? btn("clear","×",`class="x" data-id="${esc(session.id)}" aria-label="Clear lecture"`) : ""}
        </div>`;
}

function gridMarkup(row) {
    const g = row.settings;
    const current = currentSessions().filter((s) => !s.displaced);
    const lunch = g.lunchMins && g.lunchAfter > 0 && g.lunchAfter < g.periods ? g.lunchAfter : 0;
    const columns = periods(g).flatMap((range, i) => i === lunch - 1
        ? [{i, range}, {break:true}] : [{i, range}]);
    let body = '<div class="hd day-label grid-corner" style="grid-column:1;grid-row:1">Day</div>';
    body += columns.map((entry, i) => entry.break
        ? `<div class="hd" title="Lunch" style="grid-row:1;grid-column:${i+2}">☕</div>`
        : `<div class="tm" style="text-align:center;grid-row:1;grid-column:${i+2}">
           <b>P${entry.i+1}</b>${entry.range.map(format).join("–")}</div>`).join("");
    g.days.forEach((day,i) => {
        const gridRow = i + 2;
        body += `<div class="hd day-label" style="grid-column:1;grid-row:${gridRow}">${weekdays[day]}</div>`;
        columns.forEach((entry,j) => {
            const col = j + 2;
            if (entry.break) {
                body += `<div class="brk" style="grid-column:${col};grid-row:${gridRow}"></div>`;
                return;
            }
            const p = entry.i;
            const s = current.find((sl) => sl.day === day && p >= sl.period && p < sl.period + sl.span);
            if (!s || s.period === p) body += slotMarkup(day,p,col,gridRow,s);
        });
    });
    const filled = current.filter((s) => s.assignment_id).reduce((n,s) => n + s.span,0);
    return `<div class="card">
      <div class="grid-heading">
        <div><h1>${esc(yearName())} · ${esc(row.name)}</h1><p class="hint">${esc(branchName())} · ${filled}/${g.days.length*g.periods} periods filled</p></div>
        ${mode === "make" ? `<div class="grid-actions">
          ${btn("auto", "Auto-fill", 'class="pri"')}${btn("clear-all", "Clear all")}
        </div>` : ""}
      </div>
      <p class="hint">${mode === "make" ? '<span class="pointer-help">Drag a teacher to a period, or tap a teacher and then a period. Right-click a lecture to set its room.</span><span class="touch-help">Tap a teacher, then tap a period. Tap a booked lecture to change its room.</span>'  : "Switch to Maker to schedule teachers."}</p>
      ${mode === "make" ? `<div class="selection-bar noprint">
        ${btn("select-mode", selecting ? "Done selecting" : "Select periods", `aria-pressed="${selecting}"`)}
        ${selection.size ? `<span>${selection.size} selected</span>${btn("merge","Merge")}${btn("unmerge","Unmerge")}
        ${btn("empty","Empty")}${btn("deselect","Deselect")}` : ""}
      </div>` : ""}
      <div class="grid-scroll" data-section="${esc(row.id)}" tabindex="0" aria-label="Scrollable weekly grid"><div class="grid"
        style="grid-template-columns:54px ${columns.map((c) => c.break ? "29px" : "minmax(var(--period-min, 106px),1fr)").join(" ")}">${body}</div></div>
    </div>`;
}

function emptyWorkspace() {
    const [action, label, message] = !academicYear
        ? ["new-academic-year", "Add academic year", "Create an academic year to start a timetable."]
        : !term
        ? ["new-term", "Add semester", "This academic year has no semesters yet."]
        : !branch
        ? ["new-branch", "Add branch", "This semester has no branches yet."]
        : !year
        ? ["new-group", "Add year", "This branch has no years yet."]
        : ["new-section", "Add class", "This year has no classes yet."];
    return `<div class="card empty"><h1>${mode === "edit" ? "Set up a class timetable" : "Start a class timetable"}</h1>
        <p>${message}</p>${btn(action,label,'class="pri"')}</div>`;
}

function renderWorkspace() {
    const ws = $("workspace");
    const previous = ws.querySelector(".grid-scroll");
    if (previous && previous.dataset.section === sectionId) gridScroll = previous.scrollLeft;
    const row = section();
    const displaced = mode === "make" ? currentSessions().filter((s) => s.displaced) : [];
    ws.innerHTML = row
        ? (mode === "edit" ? settingsCard(row) : "") + gridMarkup(row) + (displaced.length
            ? `<div class="card displaced"><h2>Displaced sessions</h2><p class="hint">Choose a new slot or dismiss the record.</p>
            ${displaced.map((s) => `<div class="displaced-row"><span>${esc(s.displaced)}</span><div>
            ${s.assignment_id ? btn("move","Reschedule",`data-id="${esc(s.id)}"`) : ""}
            ${btn("clear","Dismiss",`data-id="${esc(s.id)}"`)}</div></div>`).join("")}</div>` : "")
        : emptyWorkspace();
    ws.setAttribute("aria-busy", "false");
    const current = ws.querySelector(".grid-scroll");
    if (current) current.scrollLeft = gridScroll;
    const form = $("settings-form");
    if (form) {
        form.onsubmit = (event) => {
            event.preventDefault();
            const values = new FormData(form);
            const settings = Object.fromEntries([...values].filter(([k]) => k !== "days")
                .map(([k,v]) => [k,k === "start" ? v : Number(v)]));
            settings.days = values.getAll("days").map(Number);
            write("settings", {section:sectionId,settings});
        };
    }
    const home = $("home-room-form");
    if (home) {
        home.onsubmit = (event) => {
            event.preventDefault();
            write("home_room", {section:sectionId, number:new FormData(home).get("number")});
        };
    }
}

function render() {
    renderScope();
    renderRoster();
    renderWorkspace();
    highlight();
}

function hidePopup() { $("slot-popover").hidden = true; }

function showPopup(slot, message, override) {
    const pop = $("slot-popover");
    pop.innerHTML = `<button type="button" class="close-pop" aria-label="Dismiss message">×</button>
        <p>${esc(message)}</p>${override ? '<button type="button" class="pri">Place anyway</button>' : ""}`;
    pop.querySelector(".close-pop").onclick = hidePopup;
    if (override) pop.querySelector(".pri").onclick = override;
    pop.hidden = false;
    const rect = slot.getBoundingClientRect();
    pop.style.left = `${Math.max(8, Math.min(rect.left, window.innerWidth - pop.offsetWidth - 8))}px`;
    pop.style.top = `${rect.bottom + pop.offsetHeight + 6 < window.innerHeight ? rect.bottom + 4
        : Math.max(8, rect.top - pop.offsetHeight - 4)}px`;
}

function placement(person = armed) {
    return {section:sectionId, ...person};
}

async function highlight(person = armed) {
    const token = ++paintToken;
    document.querySelectorAll(".slot").forEach((slot) => slot.classList.remove("valid","bad","warn"));
    if (!person || !sectionId || mode !== "make") return;
    try {
        const result = await api("validate", placement(person));
        if (token !== paintToken || result.revision !== state.revision || !result.slots) return;
        document.querySelectorAll(".slot").forEach((slot) => {
            const kind = result.slots[`${slot.dataset.d}-${slot.dataset.p}`]?.kind;
            if (kind) slot.classList.add({valid:"valid", blocking:"bad", warning:"warn"}[kind]);
        });
    } catch {
        // A temporary preview failure does not bypass validation on write.
    }
}

function place(slot, person = armed) {
    if (!person) return;
    return write("place", {...placement(person), day:Number(slot.dataset.d), period:Number(slot.dataset.p)}, slot);
}

function assignmentDialog(teacher, template, existing = false) {
    const row = section();
    if (!row) return;
    const editing = Boolean(teacher);
    modal(existing ? "Edit class assignment" : editing ? "Import teacher" : "Add new teacher", `
      <p class="hint">Destination · ${esc(get("academic_years",academicYear)?.name)} · ${esc(get("terms",term)?.name)} · ${esc(branchName())} · ${esc(yearName())} · ${esc(row.name)}</p>
      <div class="profile"><strong>Shared teacher profile ${teacher ? `· #${teacher.number}` : ""}</strong>
        ${editing && !existing ? `<p>${esc(teacher.name)} · ${esc(teacher.department)}</p>` : `
          ${editing ? '<label><input style="width:auto" type="checkbox" id="edit-profile"> Edit profile across all classes</label>' : ""}
          <fieldset id="profile-fields" ${editing ? "disabled" : ""}>
            ${field("name","Teacher name",teacher?.name,"text","required maxlength=120")}
            ${field("department","Department",teacher?.department,"text","maxlength=120")}
          </fieldset>`}
      </div>
      ${field("subject","Subject in this class",template?.subject,"text","maxlength=120")}
      ${field("weekly","Weekly lecture target (optional)",template?.weekly,"number","min=0 max=112 step=1")}
      ${existing ? btn("remove-assignment","Remove from roster",`class="dng" data-id="${esc(template.id)}"`) : ""}`,
    async (values) => {
        const data = {
            section:sectionId, teacher:teacher?.id, subject:values.subject,
            weekly:values.weekly === "" ? null : Number(values.weekly),
        };
        if (values.name !== undefined) {
            data.profile = {name:values.name, department:values.department};
        }
        await write("assignment", data);
    });
    const editProfile = $("edit-profile");
    if (editProfile) editProfile.onchange = () => $("profile-fields").disabled = !editProfile.checked;
}

function importDialog() {
    if (!section()) return;
    modal("Import existing teacher", `<p class="hint">Search the college directory by name, subject or display number.</p>
      ${field("directory","Search teachers","","search",'id="directory-search"')}
      <div id="directory-results"></div>`);
    const input = $("directory-search");
    const renderResults = () => {
        const query = input.value.trim().toLowerCase();
        const results = teachers().filter((t) => {
            const subjects = draft().assignments.filter((a) => a.teacher_id === t.id).map((a) => a.subject);
            return `${t.number} ${t.name} ${t.department} ${subjects.join(" ")}`.toLowerCase().includes(query);
        });
        $("directory-results").innerHTML = results.map((t) => {
            const assignment = roster().find((a) => a.teacher_id === t.id);
            return `<div class="result-row"><span><b>#${t.number} · ${esc(t.name)}</b><small>${esc(t.department)}</small></span>
              ${btn("import-choice",assignment ? "Open assignment" : "Select",`data-id="${esc(t.id)}"`)}</div>`;
        }).join("") || '<p class="hint">No matching teachers.</p>';
    };
    input.oninput = renderResults;
    renderResults();
    input.focus();
}

function importChoice(id) {
    const teacher = get("teachers", id);
    const existing = roster().find((a) => a.teacher_id === id);
    if (existing) return assignmentDialog(teacher, existing, true);
    const choices = draft().assignments.filter((a) => a.teacher_id === id);
    if (choices.length <= 1) return assignmentDialog(teacher, choices[0]);
    modal("Choose an assignment to copy", choices.map((a) => {
        const s = get("sections", a.section_id);
        const group = get("groups", s.group_id);
        const sourceBranch = get("branches", group.branch_id);
        const sourceTerm = get("terms", sourceBranch.term_id);
        const sourceYear = get("academic_years", sourceTerm.academic_year_id);
        return `<div class="result-row"><span><b>${esc(a.subject || "Untitled subject")}</b>
          <small>${esc(`${sourceYear.name} · ${sourceTerm.name} · ${sourceBranch.name} · ${group.year} · ${s.name}`)}</small></span>
          ${btn("copy-assignment","Copy",`data-id="${esc(a.id)}"`)}</div>`;
    }).join(""));
}

function structureDialog() {
    modal("Manage classes", `<div class="button-list">
      ${btn("new-academic-year","+ Academic year")}
      ${btn("new-term","+ Semester",academicYear ? "" : "disabled")}
      ${btn("new-branch","+ Branch",term ? "" : "disabled")}
      ${btn("new-group","+ Year",branch ? "" : "disabled")}
      ${btn("new-section","+ Class",year ? 'class="pri"' : "disabled")}
      </div>`);
}

function newSection() {
    modal("New class", `<p class="hint">${esc(branchName())} · ${esc(yearName())}</p>
        ${field("name","Class or section name","","text","required maxlength=120")}`,
    (v) => write("section", {...v,group:year}), "Create class");
}

function renameSection(duplicate) {
    const row = section();
    modal(duplicate ? "Duplicate class" : "Rename class", `
      ${duplicate ? '<p class="hint">Copies the roster and day settings. The new grid starts empty.</p>' : ""}
      ${field("name","Class name",duplicate ? `${row.name} (copy)` : row.name,"text","required maxlength=120")}`,
    (v) => write("section",{section:sectionId,name:v.name,duplicate}), duplicate ? "Duplicate" : "Rename");
}

function roomDialog(id) {
    const r = get("rooms",id);
    modal(r ? "Edit room" : "Add room", `${field("name","Room name",r?.name,"text","required maxlength=120")}
      ${field("capacity","Capacity",r?.capacity ?? 0,"number","required min=0 max=100000")}
      ${r ? btn("remove-room","Remove room",`class="dng" data-id="${esc(id)}"`) : ""}`,
    (v) => write("room",{id,name:v.name,capacity:Number(v.capacity)}));
}

function roomsDialog() {
    modal("Rooms", `${draft().rooms.map((r) => `<div class="result-row">
        <span><strong>${esc(r.name)}</strong><small>Capacity ${r.capacity || "—"}</small></span>
        <div>${btn("room-view","Schedule",`data-id="${esc(r.id)}"`)}${btn("edit-room","Edit",`data-id="${esc(r.id)}"`)}</div></div>`).join("") || '<p class="hint">No rooms added.</p>'}
        <div class="button-list">${btn("new-room","+ Add room",'class="pri"')}</div>`);
}

function roomNumberField(label, current, placeholder) {
    return `${field("number",label,current,"text",`maxlength=120 list="known-room-numbers" placeholder="${esc(placeholder)}"`)}
      <datalist id="known-room-numbers">${draft().rooms.map((r) => `<option value="${esc(r.name)}"></option>`).join("")}</datalist>`;
}

function lectureRoomDialog(id) {
    const session = get("sessions", id);
    const assignment = get("assignments", session?.assignment_id);
    if (!assignment || session.displaced) return;
    const teacher = get("teachers", assignment.teacher_id);
    const home = get("rooms", section()?.home_room_id)?.name;
    const room = get("rooms", session.room_id)?.name;
    modal("Set lecture room", `<p>${esc(session.subject || assignment.subject || teacher.name)}</p>
      <p class="hint">${esc(teacher.name)} · ${weekdays[session.day]} P${session.period+1}</p>
      ${roomNumberField("Room number", room, home || "Room number")}
      <p class="hint">${home ? `Leave blank to use the home room, ${esc(home)}.` : "Leave blank to clear the room."}</p>`,
    (v) => write("lecture", {id,number:v.number}), "Save room");
}

function lectureDialog(id) {
    const s = get("sessions", id);
    if (!s?.assignment_id) return;
    const a = get("assignments", s.assignment_id);
    const t = get("teachers", a.teacher_id);
    modal("Lecture details", `<p class="hint">${esc(t.name)} · ${weekdays[s.day]} P${s.period+1}${s.span > 1 ? `–P${s.period+s.span}` : ""}</p>
      ${field("subject",`Subject override (class default: ${a.subject || "blank"})`,s.subject,"text","maxlength=120")}
      <div class="button-list">${btn("lecture-room","Set room",`data-id="${esc(id)}"`)}${btn("move","Move lecture",`data-id="${esc(id)}"`)}
      ${btn("clear","Clear lecture",`data-id="${esc(id)}"`)}</div>`,
    (v) => write("lecture", {id,subject:v.subject}));
}

async function freeDialog(slot) {
    const token = ++lookupToken;
    const day = Number(slot.dataset.d);
    const period = Number(slot.dataset.p);
    const result = await api("validate", {section:sectionId, day, period, lookup:true});
    if (token !== lookupToken || !slot.isConnected || $("dialog").open) return;
    if (!result.teachers || result.revision !== state.revision) return status(result.message || "Refresh the workspace and try again.");
    modal(`Free teachers · ${weekdays[day]} P${period+1}`, result.teachers.map((entry) => {
        const a = get("assignments", entry.assignment);
        const t = get("teachers", a.teacher_id);
        return `<div class="result-row"><span><b>${esc(t.name)}</b><small>${esc(a.subject)}
          ${entry.result.kind === "warning" ? " · Above target" : ""}</small></span>
          ${btn("place-free","Place",`data-id="${esc(a.id)}" data-day="${day}" data-period="${period}"`)}</div>`;
    }).join("") || '<p class="hint">No roster teachers are free for this slot.</p>');
}

function viewsDialog() {
    if (!term) return status("Create a semester first.");
    modal("Timetable views", `<div class="button-list">
      <a class="button" href="/draft/${encodeURIComponent(term)}/" target="_blank" rel="noopener">Master timetable</a>
      ${btn("teacher-picker","Teacher timetable")}
    </div>`);
}

function teacherPicker() {
    const branches = new Set(draft().branches.filter((b) => b.term_id === term).map((b) => b.id));
    const groups = new Set(draft().groups.filter((g) => branches.has(g.branch_id)).map((g) => g.id));
    const sections = new Set(draft().sections.filter((s) => groups.has(s.group_id)).map((s) => s.id));
    const assigned = new Set(draft().assignments.filter((a) => sections.has(a.section_id)).map((a) => a.teacher_id));
    const roster = teachers().filter((t) => assigned.has(t.id)).sort((a,b) => a.name.localeCompare(b.name));
    modal("Teacher timetable", `${field("teacher-view-search","Search by name or ID number","","search",
        'id="teacher-view-search"')}<div id="teacher-view-results" class="teacher-view-results"></div>`);
    const input = $("teacher-view-search");
    input.oninput = () => {
        const query = input.value.trim().toLowerCase().replace(/^#/, "");
        $("teacher-view-results").innerHTML = roster.filter((t) => `${t.name.toLowerCase()} ${t.number}`.includes(query))
            .map((t) => `<div class="result-row"><span><b>${esc(t.name)}</b><small>#${t.number}</small></span>
              <a class="button" href="/draft/${encodeURIComponent(term)}/teacher/${encodeURIComponent(t.id)}/"
                target="_blank" rel="noopener" aria-label="Open timetable for ${esc(t.name)}">Open</a></div>`)
            .join("") || '<p class="hint">No matching teachers in this semester.</p>';
    };
    input.oninput();
    input.focus();
}

function toggleSlot(slot) {
    const day = Number(slot.dataset.d), period = Number(slot.dataset.p), span = Number(slot.dataset.span);
    const keys = Array.from({length:span}, (_,i) => `${day}-${period+i}`);
    const all = keys.every((key) => selection.has(key));
    keys.forEach((key) => all ? selection.delete(key) : selection.add(key));
    renderWorkspace();
    highlight();
    document.querySelector(`.slot[data-d="${day}"][data-p="${period}"]`)?.focus({preventScroll:true});
}

function act(button) {
    const {action,id} = button.dataset;
    const activeSection = {section:sectionId};
    switch (action) {
    case "structure": return structureDialog();
    case "new-academic-year": return modal("New academic year",
        field("name","Academic year name","","text",'required maxlength=120 placeholder="2025-26"'),
        (v) => write("academic_year",v),"Create academic year");
    case "new-term": return modal("New semester",
        field("name","Semester name","","text",'required maxlength=120 placeholder="Semester I"'),
        (v) => write("term",{...v,academic_year:academicYear}),"Create semester");
    case "new-branch": return modal("New branch",field("name","Branch name","","text","required maxlength=120"),
        (v) => write("branch",{...v,term}),"Create branch");
    case "new-group": return modal("New year",field("year","Year","","text","required maxlength=120"),
        (v) => write("group",{...v,branch}),"Create year");
    case "new-section": return newSection();
    case "rename": return renameSection(false);
    case "duplicate": return renameSection(true);
    case "copy-settings": return write("settings",{...activeSection,all:true});
    case "delete-section": return write("remove_section",{id:sectionId});
    case "arm":
        if (mode !== "make") return status("Switch to Maker to schedule a teacher.");
        armed = armed?.assignment === id ? null : {assignment:id};
        selecting = false;
        hidePopup();
        renderRoster();
        $("roster-list").querySelector('[data-id="' + CSS.escape(id) + '"]').focus({preventScroll:true});
        return highlight();
    case "assignment": {
        const a = get("assignments", id);
        return assignmentDialog(get("teachers",a.teacher_id),a,true);
    }
    case "import-choice": return importChoice(id);
    case "copy-assignment": {
        const a = get("assignments",id);
        return assignmentDialog(get("teachers",a.teacher_id),a);
    }
    case "teacher-view":
        window.open(`/draft/${encodeURIComponent(term)}/teacher/${encodeURIComponent(id)}/`,"_blank","noopener");
        return;
    case "remove-assignment": return write("remove_assignment",{id});
    case "rooms": return roomsDialog();
    case "teacher-picker": return teacherPicker();
    case "lecture-room": return lectureRoomDialog(id);
    case "room-view":
        if (term) window.open("/draft/" + encodeURIComponent(term) + "/room/" + encodeURIComponent(id) + "/", "_blank", "noopener");
        return;
    case "new-room": return roomDialog();
    case "edit-room": return roomDialog(id);
    case "remove-room": return write("remove_room",{id});
    case "clear": return write("clear",{id});
    case "clear-all": return write("clear_all",activeSection);
    case "auto": return write("auto",activeSection);
    case "move":
        mode = "make";
        close();
        armed = {source:id};
        render();
        return status("Choose the destination period.");
    case "deselect":
        selection.clear();
        render();
        return;
    case "select-mode":
        selecting = !selecting;
        armed = null;
        render();
        return;
    case "merge":
    case "unmerge":
    case "empty":
        return write(action,{...activeSection,cells:[...selection].map((k) => k.split("-").map(Number))});
    case "place-free": {
        const slot = document.querySelector(`.slot[data-d="${button.dataset.day}"][data-p="${button.dataset.period}"]`);
        close();
        if (slot) return place(slot,{assignment:id});
        return;
    }
    case "restore": close(); $("backup-file").click(); return;
    case "print": close(); window.print(); return;
    }
}

document.addEventListener("contextmenu", (event) => {
    if (!state || mode !== "make") return;
    const slot = event.target.closest(".slot.full");
    if (!slot) return;
    event.preventDefault();
    lookupToken++;
    hidePopup();
    lectureRoomDialog(slot.dataset.session);
});

document.addEventListener("pointerdown", (event) => {
    if (!$("slot-popover").contains(event.target)) hidePopup();
    if (!$("status").contains(event.target)) $("status").hidden = true;
});

document.addEventListener("click", (event) => {
    if (!state) return;
    lookupToken++;
    const button = event.target.closest("[data-action]");
    if (button) {
        Promise.resolve(act(button)).catch((error) => status(error.message));
        return;
    }
    const slot = event.target.closest(".slot");
    if (!slot || mode !== "make") return;
    if (selecting || event.ctrlKey || event.metaKey) {
        toggleSlot(slot);
    } else if (armed) {
        place(slot);
    } else if (get("sessions",slot.dataset.session)?.assignment_id) {
        lectureDialog(slot.dataset.session);
    } else {
        freeDialog(slot).catch((error) => status(error.message));
    }
});

document.addEventListener("keydown", (event) => {
    if (!state) return;
    if (event.key === "Escape") hidePopup();
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z" &&
        !event.target.matches("input,textarea,select") && !$("dialog").open) {
        event.preventDefault();
        if (state.undo) write("undo");
    }
    if (event.target.matches(".slot") && ["Enter"," "].includes(event.key)) {
        event.preventDefault();
        event.target.dispatchEvent(new MouseEvent("click",{bubbles:true,ctrlKey:event.ctrlKey,metaKey:event.metaKey}));
    }
});

let dragged;
document.addEventListener("dragstart", (event) => {
    const element = event.target.closest('[draggable="true"]');
    if (!element || mode !== "make") return;
    dragged = element.dataset.teacherChip ? {assignment:element.dataset.teacherChip} : {source:element.dataset.session};
    event.dataTransfer.setData("text/plain","ClashOFClasses placement");
    event.dataTransfer.effectAllowed = "copyMove";
    hidePopup();
    setTimeout(() => dragged && highlight(dragged), 0);
});
document.addEventListener("dragend", () => {
    dragged = null;
    highlight();
});
document.addEventListener("dragover", (event) => {
    const slot = event.target.closest(".slot");
    if (slot && dragged) { event.preventDefault(); slot.classList.add("over"); }
});
document.addEventListener("dragleave", (event) => event.target.closest(".slot")?.classList.remove("over"));
document.addEventListener("drop", (event) => {
    const slot = event.target.closest(".slot");
    if (slot && dragged) {
        event.preventDefault();
        slot.classList.remove("over");
        place(slot,dragged);
    }
});

for (const id of ["academic-year","term","branch","year","section"]) {
    $(id).onchange = () => {
        resetPlacement();
        if (id === "academic-year") { academicYear = $(id).value; term = branch = year = sectionId = undefined; }
        if (id === "term") { term = $(id).value; branch = year = sectionId = undefined; }
        if (id === "branch") { branch = $(id).value; year = sectionId = undefined; }
        if (id === "year") { year = $(id).value; sectionId = undefined; }
        if (id === "section") sectionId = $(id).value;
        render();
    };
}
for (const id of ["edit","make"]) {
    $(id).onclick = () => { mode = id; resetPlacement(); render(); };
}
$("structure").onclick = structureDialog;
$("add-teacher").onclick = () => assignmentDialog();
$("import-teacher").onclick = importDialog;
$("teacher-search").oninput = renderRoster;
$("undo").onclick = () => write("undo");
$("views").onclick = () => viewsDialog();
$("publish").onclick = () => modal("Publish this semester",`<p>Publish the current class, teacher and master timetables for
    <strong>${esc(get("academic_years",academicYear)?.name)} · ${esc(get("terms",term)?.name)}</strong>? Anyone with a public link can view them.</p>`,
    () => write("publish",{term}),"Publish");
$("tools").onclick = () => modal("Timetable tools",`<div class="button-list">
    ${btn("rooms","Rooms")}<a class="button" href="/api/backup/">Export JSON</a>
    ${btn("restore","Restore JSON")}${btn("print","Print grid")}</div>`);
$("backup-file").onchange = async (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    try {
        if (file.size > 5 * 1024 * 1024) throw new Error("Choose a JSON backup under 5 MB.");
        const backup = JSON.parse(await file.text());
        await write("restore",{backup});
    } catch (error) {
        status(error.message);
    }
};

try {
    const next = await api("state");
    if (!next.draft) throw new Error(next.message);
    showState(next);
} catch (error) {
    $("workspace").textContent = error.message;
    $("workspace").setAttribute("aria-busy","false");
}
