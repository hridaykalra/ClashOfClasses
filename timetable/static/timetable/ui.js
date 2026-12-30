export const $ = (id) => document.getElementById(id);
export const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[c]);
export const option = (value, label, selected) => `<option value="${esc(value)}" ${value === selected ? "selected" : ""}>${esc(label)}</option>`;
export const btn = (action, label, extra = "") => `<button type="button" data-action="${action}" ${extra}>${esc(label)}</button>`;
export const field = (name, label, value = "", type = "text", options = "") => (
    `<label>${esc(label)}<input name="${name}" type="${type}" value="${esc(value)}" ${options}></label>`
);
export function minutes(text) {
    const [hours, mins] = text.split(":").map(Number);
    return hours * 60 + mins;
}
export function format(n) {
    const hour = Math.floor(n / 60) % 24;
    return `${hour % 12 || 12}:${String(n % 60).padStart(2, "0")} ${hour >= 12 ? "PM" : "AM"}`;
}
export function periods(grid) {
    let start = minutes(grid.start);
    return Array.from({length:grid.periods}, (_, period) => {
        const range = [start, start + grid.dur];
        start += grid.dur + grid.gap + (period + 1 === grid.lunchAfter ? grid.lunchMins : 0);
        return range;
    });
}
export function color(id) {
    return [...id].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 360, 0);
}
export function dismissOnBackdrop(dialog) {
    dialog.onclick = (event) => {
        if (event.target !== dialog) return;
        const {left, right, top, bottom} = dialog.getBoundingClientRect();
        if (event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom) {
            dialog.close();
        }
    };
}
export function modal(title, content, onSubmit, label = "Save") {
    const dialog = $("dialog");
    dialog.innerHTML = `<h2 id="dialog-title">${esc(title)}</h2><form>${content}
        <p class="error" role="alert" hidden></p>
        <div class="acts"><button type="button" data-close>${onSubmit ? "Cancel" : "Close"}</button>
        ${onSubmit ? `<button type="submit" class="pri">${esc(label)}</button>` : ""}</div></form>`;
    dismissOnBackdrop(dialog);
    const form = dialog.querySelector("form");
    dialog.querySelector("[data-close]").onclick = () => dialog.close();
    form.onsubmit = async (event) => {
        event.preventDefault();
        if (!onSubmit) return;
        const error = form.querySelector(".error");
        error.hidden = true;
        try {
            await onSubmit(Object.fromEntries(new FormData(form)), form);
        } catch (problem) {
            if (dialog.contains(error)) {
                error.textContent = problem.message;
                error.hidden = false;
            }
        }
    };
    if (!dialog.open) dialog.showModal();
    return form;
}
export function close() {
    $("dialog").close();
}
