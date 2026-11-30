// Price Targets live: starts the GitHub live job every 30 minutes while the New York market is open, and outside
// market hours only when a new fill is waiting on the fills tab. GitHub's own schedule skips most runs, so this
// time trigger replaces it. A second, one-minute trigger (checkFills) starts the job as soon as a fill entered on the page
// appears, so fills reach the page in minutes, not on the next 30-minute tick (Kilian 2026-11-30: "is there a good reason
// fills can't be put on the page straight away"). Page writes go through the Sheets API, which fires no onEdit/onChange
// trigger, hence the one-minute check; it reads the fills tab and calls GitHub only for a fill it has not started a run for.
// Setup: Script property GITHUB_TOKEN = a fine-grained GitHub token for
// kiliantaylor/portfolio-management-settings with "Actions: Read and write"; then run setup() once.
const WORKFLOW = 'https://api.github.com/repos/kiliantaylor/portfolio-management-settings/actions/workflows/live.yml/dispatches';

function marketOpen_(d) {
  const ny = Utilities.formatDate(d, 'America/New_York', 'u HH:mm').split(' ');  // u = day of week, 1 = Monday
  return +ny[0] <= 5 && ny[1] >= '09:25' && ny[1] <= '16:20';
}

function newFillIds_() {  // ids (column B) of rows whose status (column J) is still "new"
  const sh = SpreadsheetApp.getActive().getSheetByName('fills');
  const n = sh.getLastRow();
  if (n < 2) return [];
  return sh.getRange(2, 2, n - 1, 9).getValues().filter(r => String(r[8]) === 'new').map(r => String(r[0]));
}

function newFillWaiting_() { return newFillIds_().length > 0; }

function dispatch_() {
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  const res = UrlFetchApp.fetch(WORKFLOW, {
    method: 'post', contentType: 'application/json', muteHttpExceptions: true,
    headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' },
    payload: JSON.stringify({ ref: 'main' }) });
  if (res.getResponseCode() !== 204) throw new Error('GitHub ' + res.getResponseCode() + ': ' + res.getContentText());
}

// The one-minute fill trigger installs itself from the 30-minute one, so no manual setup() is needed for it.
function ensureFillTrigger_() {
  if (!ScriptApp.getProjectTriggers().some(t => t.getHandlerFunction() === 'checkFills'))
    ScriptApp.newTrigger('checkFills').timeBased().everyMinutes(1).create();
}

function runLive() {
  ensureFillTrigger_();
  if (!marketOpen_(new Date()) && !newFillWaiting_()) return;
  dispatch_();
}

// Every minute: start the live job once for each new fill. A fill whose run did not clear it is picked up again by runLive.
function checkFills() {
  const ids = newFillIds_();
  const props = PropertiesService.getScriptProperties();
  const started = JSON.parse(props.getProperty('STARTED_FOR') || '[]');
  if (!ids.some(id => started.indexOf(id) < 0)) return;
  dispatch_();
  props.setProperty('STARTED_FOR', JSON.stringify(ids));
}

function setup() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('runLive').timeBased().everyMinutes(30).create();
  ScriptApp.newTrigger('checkFills').timeBased().everyMinutes(1).create();
  runLive();
}
