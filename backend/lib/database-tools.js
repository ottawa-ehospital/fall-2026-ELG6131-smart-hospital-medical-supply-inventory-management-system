// Read-only lookups in the existing eHospital database, exposed to the model as tools.
// The database is reached through the course API (POST /sql/select only allows SELECT).
// Values from the model are always passed as SQL replacements, never pasted into SQL.

const DB_API_URL = (process.env.EHOSPITAL_DB_API_URL || 'https://aetab8pjmb.us-east-1.awsapprunner.com').replace(/\/$/, '');
const MAX_ROWS = 20;

async function selectRows(sql, replacements = {}) {
  const response = await fetch(`${DB_API_URL}/sql/select`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sql, replacements }),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body?.error || `Database API returned ${response.status}`);
  }
  return Array.isArray(body.data) ? body.data : [];
}

export const databaseTools = [
  {
    type: 'function',
    name: 'find_patients_by_condition',
    description:
      'Search the eHospital database for patients whose medical history includes a condition (for example "depression"). Returns patient IDs, names, severity, status and diagnosis date.',
    parameters: {
      type: 'object',
      properties: {
        condition: {
          type: 'string',
          description: 'Condition to search for, e.g. "depression".',
        },
      },
      required: ['condition'],
      additionalProperties: false,
    },
  },
  {
    type: 'function',
    name: 'get_patient_record',
    description:
      'Get one patient\'s record from the eHospital database: basic details, medical history, diagnoses and family history. Provide either patient_id or patient_name.',
    parameters: {
      type: 'object',
      properties: {
        patient_id: {
          type: ['integer', 'null'],
          description: 'Numeric patient ID, if known.',
        },
        patient_name: {
          type: ['string', 'null'],
          description: 'Full or partial patient name, if the ID is not known.',
        },
      },
      required: ['patient_id', 'patient_name'],
      additionalProperties: false,
    },
  },
];

async function findPatientsByCondition({ condition }) {
  const text = String(condition || '').trim();
  if (!text) return { error: 'Please provide a condition to search for.' };
  // Use the word stem so "depression" also matches "depressive".
  const stem = text.toLowerCase().startsWith('depress') ? 'depress' : text;
  const patients = await selectRows(
    `SELECT p.patient_id, p.name, mh.\`condition\`, mh.severity, mh.status, mh.diagnosis_date
       FROM medical_history mh
       JOIN patients_registration p ON p.patient_id = mh.patient_id
      WHERE mh.\`condition\` LIKE :pattern
      ORDER BY mh.diagnosis_date DESC
      LIMIT ${MAX_ROWS}`,
    { pattern: `%${stem}%` }
  );
  return { condition: text, count: patients.length, patients };
}

// Under 18 on today's date, worked out by code from the stored date of birth
// (the AI model is told never to calculate ages itself).
export function isUnder18(dob, today = new Date()) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(dob || ''));
  if (!m) return false;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const ty = today.getUTCFullYear(), tm = today.getUTCMonth() + 1, td = today.getUTCDate();
  const age = ty - y - (tm < mo || (tm === mo && td < d) ? 1 : 0);
  return age < 18;
}

export const UNDER_18_NOTE =
  'Under 18 according to the date of birth. The knowledge base covers adults only, so its evidence may not apply to this patient.';

async function getPatientRecord({ patient_id, patient_name }) {
  let patients;
  // Only non-sensitive identity fields are returned (no health card, insurance or contact details).
  const identityColumns = 'patient_id, name, dob, gender';
  if (Number.isInteger(patient_id)) {
    patients = await selectRows(
      `SELECT ${identityColumns} FROM patients_registration WHERE patient_id = :id LIMIT 1`,
      { id: patient_id }
    );
  } else if (patient_name && String(patient_name).trim()) {
    patients = await selectRows(
      `SELECT ${identityColumns} FROM patients_registration WHERE name LIKE :name LIMIT 5`,
      { name: `%${String(patient_name).trim()}%` }
    );
  } else {
    return { error: 'Please provide a patient ID or name.' };
  }

  if (!patients.length) return { found: false, message: 'No matching patient was found.' };
  if (patients.length > 1) {
    return {
      found: false,
      message: 'Several patients match this name. Ask the user which one they mean.',
      candidates: patients,
    };
  }

  const patient = patients[0];
  const id = { id: patient.patient_id };
  // Only fields with meaningful content are returned. The course database's free-text
  // notes/treatment fields and placeholder diagnosis codes (DX...) hold generated filler text.
  const [medicalHistory, diagnoses, familyHistory] = await Promise.all([
    selectRows(
      `SELECT \`condition\`, severity, status, diagnosis_date, followup_required
         FROM medical_history WHERE patient_id = :id ORDER BY diagnosis_date DESC LIMIT ${MAX_ROWS}`,
      id
    ),
    selectRows(
      `SELECT diagnosis_code, diagnosis_description, diagnosis_date
         FROM diagnosis WHERE patient_id = :id AND diagnosis_code NOT LIKE 'DX%'
         ORDER BY diagnosis_date DESC LIMIT ${MAX_ROWS}`,
      id
    ),
    selectRows(
      `SELECT relation, \`condition\` FROM family_history WHERE patient_id = :id LIMIT ${MAX_ROWS}`,
      id
    ),
  ]);

  return {
    found: true,
    patient,
    medicalHistory,
    diagnoses,
    familyHistory,
    // Worked out by code so the model never guesses age from the date of birth
    // (it does not know today's date and has called a 20-year-old "17").
    ageGroup: isUnder18(patient.dob) ? 'under 18' : 'adult (18 or older)',
    ...(isUnder18(patient.dob) ? { ageNote: UNDER_18_NOTE } : {}),
  };
}

export async function runDatabaseTool(name, argumentsJson) {
  try {
    const args = typeof argumentsJson === 'string' ? JSON.parse(argumentsJson || '{}') : argumentsJson || {};
    if (name === 'find_patients_by_condition') return await findPatientsByCondition(args);
    if (name === 'get_patient_record') return await getPatientRecord(args);
    return { error: `Unknown tool: ${name}` };
  } catch (error) {
    console.error(`[Database] ${name} failed:`, error);
    return { error: `Database lookup failed: ${error.message}` };
  }
}
