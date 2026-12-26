// Run in mongosh against the Compose MongoDB instance.
use("vox");
db.audit.find(
  { human_handoff: true },
  { visit_id: 1, decision: 1, timestamp: 1 },
);
db.audit.findOne({ _id: "evaluation-06" });
// For normal UI runs, use their returned event_id instead of evaluation-06.
