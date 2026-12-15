// Evidence-linked patient summary.
//
// Step 1: read the patient's record from the eHospital database (read-only).
// Step 2: ask the model to search the knowledge base for evidence on that
//         patient's conditions and write a short, cited summary.
// The patient details shown on screen come straight from the database, not from
// the model, so they cannot be changed or invented by the AI.

import { runDatabaseTool } from './database-tools.js';
import { logAuditEvent } from './audit.js';

const SUMMARY_INSTRUCTIONS = `You prepare short evidence summaries for clinicians about one patient in the eHospital system.
You receive the patient's record from the database as JSON. The screen already shows the record, so do not repeat the patient's details.
Rules:
- Use the file_search tool to find evidence in the knowledge base that is relevant to this patient's depression-related conditions (consider severity, status and whether follow-up is required).
- The record's ageGroup field was worked out by the system and is the only source for the patient's age group. Never work out or mention an age from the date of birth, and do not describe an adult patient as young or under 18.
- If the record has no depression-related condition, say that the knowledge base only covers adult depression and give no evidence summary.
- Write: one sentence on why the evidence below is relevant to this record; then two to four short bullet points on what the evidence says, each naming its source in plain words (for example "CANMAT 2023 guideline" or "a 2022 network meta-analysis"); then this final line: "Evidence information only, not a treatment plan. Clinical judgment is required."
- Use only what file_search returns. Never make up facts, numbers or sources. Do not give medication doses. Do not add diagnoses that are not in the record. Do not calculate ages.
- Keep it under 150 words.`;

const LANGUAGE_RULES = {
  en: '\n- Write in English.',
  fr: '\n- Write in Canadian French, using the formal "vous". Search the knowledge base with English keywords (the documents are in English). Keep paper titles in English. Use this final line instead: "Information sur les données probantes seulement, et non un plan de traitement. Le jugement clinique est requis."',
};

// Shown above the evidence when the patient is under 18 (decided by code, not the AI).
// Under 18 (decided by code from the date of birth): no adult evidence is shown.
const UNDER_18_SUMMARY = {
  en: 'No evidence summary: this patient is under 18 according to the date of birth in the database, and our knowledge base covers adults with depression only. Please use paediatric guidance and clinical judgment.',
  fr: "Aucun résumé des données probantes : selon la date de naissance dans la base de données, ce patient a moins de 18 ans, et notre base de connaissances ne couvre que la dépression chez l'adulte. Veuillez vous référer aux recommandations pédiatriques et au jugement clinique.",
};

export function registerPatientSummaryRoute(app, deps) {
  const { openai, model, vectorStoreId, requireAuth, extractResponseText, extractSourceLinks } = deps;

  app.post('/patient-summary', requireAuth, async (req, res) => {
    const language = req.body?.language === 'fr' ? 'fr' : 'en';
    const rawId = req.body?.patient_id;
    const patientId = Number.isInteger(rawId) ? rawId : /^\d+$/.test(String(rawId ?? '').trim()) ? Number(rawId) : null;
    const patientName =
      patientId === null && typeof req.body?.patient_name === 'string' ? req.body.patient_name.trim().slice(0, 100) : null;

    if (patientId === null && !patientName) {
      return res.status(400).json({ error: 'Please give a patient name or ID.' });
    }
    if (!vectorStoreId) {
      return res.status(500).json({ error: 'The knowledge base is not configured (OPENAI_VECTOR_STORE_ID).' });
    }

    const lookup = { tool: 'get_patient_record', args: { patient_id: patientId, patient_name: patientName } };

    // Step 1: database record.
    const record = await runDatabaseTool('get_patient_record', { patient_id: patientId, patient_name: patientName });
    if (record.error || !record.found) {
      logAuditEvent({
        event: 'patient_summary',
        user: req.user,
        language,
        outcome: record.error ? 'error' : 'not_found',
        patient_lookups: [lookup],
      });
      return res.json({
        found: false,
        message: record.error || record.message,
        candidates: record.candidates || [],
      });
    }

    // Under 18: skip the adult evidence entirely (same answer every time, no AI call).
    if (record.ageGroup === 'under 18') {
      logAuditEvent({
        event: 'patient_summary',
        user: req.user,
        language,
        outcome: 'answered',
        question: `Patient summary: ${record.patient.name} (ID ${record.patient.patient_id})`,
        patient_lookups: [lookup],
        used_knowledge_base: false,
        sources: [],
        note: 'under 18: adult evidence not shown',
      });
      return res.json({
        found: true,
        record: {
          patient: record.patient,
          medicalHistory: record.medicalHistory,
          diagnoses: record.diagnoses,
          familyHistory: record.familyHistory,
        },
        summary: UNDER_18_SUMMARY[language],
        under_18: true,
        sources: [],
        source_links: [],
        response_id: null,
      });
    }

    // Step 2: evidence from the knowledge base.
    try {
      const response = await openai.responses.create({
        model,
        instructions: SUMMARY_INSTRUCTIONS + LANGUAGE_RULES[language],
        input: `Patient record from the eHospital database:\n${JSON.stringify(record, null, 2)}`,
        tools: [{ type: 'file_search', vector_store_ids: [vectorStoreId] }],
        tool_choice: 'required',
      });
      const summary = extractResponseText(response);
      const sourceLinks = extractSourceLinks(response);

      logAuditEvent({
        event: 'patient_summary',
        user: req.user,
        language,
        outcome: 'answered',
        question: `Patient summary: ${record.patient.name} (ID ${record.patient.patient_id})`,
        patient_lookups: [lookup],
        used_knowledge_base: true,
        sources: sourceLinks.map((s) => s.label),
        response_id: response.id,
      });

      res.json({
        found: true,
        record: {
          patient: record.patient,
          medicalHistory: record.medicalHistory,
          diagnoses: record.diagnoses,
          familyHistory: record.familyHistory,
        },
        summary,
        sources: sourceLinks.map((s) => s.label),
        source_links: sourceLinks,
        response_id: response.id,
      });
    } catch (error) {
      console.error('[Summary] Failed to create patient summary:', error?.message);
      logAuditEvent({
        event: 'patient_summary',
        user: req.user,
        language,
        outcome: 'error',
        patient_lookups: [lookup],
        error: String(error?.message || '').slice(0, 300),
      });
      res.status(500).json({ error: 'Could not create the summary. Please try again.' });
    }
  });
}
