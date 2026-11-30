CREATE DATABASE IF NOT EXISTS carequeue_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE carequeue_db;

CREATE TABLE IF NOT EXISTS providers (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  specialty VARCHAR(100) NOT NULL,
  department VARCHAR(100) NOT NULL,
  room_number VARCHAR(30) NOT NULL,
  avatar_url VARCHAR(255) NULL,
  available_days JSON NOT NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_provider_active (is_active)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS services (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  provider_id INT UNSIGNED NOT NULL,
  title VARCHAR(150) NOT NULL,
  duration_minutes SMALLINT UNSIGNED NOT NULL DEFAULT 30,
  price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  description TEXT NULL,
  CONSTRAINT fk_services_provider
    FOREIGN KEY (provider_id) REFERENCES providers(id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  INDEX idx_service_provider (provider_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS time_slots (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  provider_id INT UNSIGNED NOT NULL,
  slot_date DATE NOT NULL,
  start_time TIME NOT NULL,
  end_time TIME NOT NULL,
  is_booked TINYINT(1) NOT NULL DEFAULT 0,
  CONSTRAINT fk_slots_provider
    FOREIGN KEY (provider_id) REFERENCES providers(id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  UNIQUE KEY uq_provider_slot (provider_id, slot_date, start_time),
  INDEX idx_slot_search (provider_id, slot_date, is_booked)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS patients (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(120) NOT NULL,
  phone VARCHAR(30) NOT NULL,
  email VARCHAR(120) NOT NULL UNIQUE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_patient_phone (phone)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS appointments (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  token_number VARCHAR(20) NOT NULL UNIQUE,
  patient_id INT UNSIGNED NOT NULL,
  provider_id INT UNSIGNED NOT NULL,
  service_id INT UNSIGNED NOT NULL,
  slot_id INT UNSIGNED NOT NULL UNIQUE,
  appointment_date DATE NOT NULL,
  status ENUM(
    'confirmed',
    'checked_in',
    'in_consultation',
    'completed',
    'cancelled',
    'no_show'
  ) NOT NULL DEFAULT 'confirmed',
  check_in_time DATETIME NULL,
  notes TEXT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_app_patient
    FOREIGN KEY (patient_id) REFERENCES patients(id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_app_provider
    FOREIGN KEY (provider_id) REFERENCES providers(id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_app_service
    FOREIGN KEY (service_id) REFERENCES services(id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_app_slot
    FOREIGN KEY (slot_id) REFERENCES time_slots(id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  INDEX idx_app_date_status (appointment_date, status)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS token_counters (
  provider_id INT UNSIGNED NOT NULL,
  next_number INT UNSIGNED NOT NULL DEFAULT 100,
  PRIMARY KEY (provider_id),
  CONSTRAINT fk_token_counter_provider
    FOREIGN KEY (provider_id) REFERENCES providers(id)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

INSERT INTO providers
  (id, name, specialty, department, room_number, avatar_url, available_days)
VALUES
  (1, 'Dr. Sarah Chen, MD', 'Internal Medicine', 'General Care & Diagnostics', 'Suite 204',
   'https://images.unsplash.com/photo-1559839734-2b71ea197ec2?auto=format&fit=crop&q=80&w=240',
   JSON_ARRAY('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday')),
  (2, 'Dr. Marcus Vance, MD', 'Cardiovascular Care', 'Heart & Vascular', 'Suite 310',
   'https://images.unsplash.com/photo-1622253692010-333f2da6031d?auto=format&fit=crop&q=80&w=240',
   JSON_ARRAY('Tuesday', 'Wednesday', 'Thursday')),
  (3, 'Dr. Elena Rostova, MD', 'Pediatrics & Adolescent Care', 'Children''s Health', 'Suite 108',
   'https://images.unsplash.com/photo-1594824813575-5244beeb8c27?auto=format&fit=crop&q=80&w=240',
   JSON_ARRAY('Monday', 'Tuesday', 'Wednesday', 'Friday')),
  (4, 'Dr. James Wilson, DO', 'Dermatology & Skin Health', 'Dermatology Clinic', 'Suite 402',
   'https://images.unsplash.com/photo-1537368910025-700350fe46c7?auto=format&fit=crop&q=80&w=240',
   JSON_ARRAY('Monday', 'Thursday', 'Friday'))
ON DUPLICATE KEY UPDATE
  name = VALUES(name),
  specialty = VALUES(specialty),
  department = VALUES(department),
  room_number = VALUES(room_number),
  avatar_url = VALUES(avatar_url),
  available_days = VALUES(available_days);

INSERT INTO services
  (id, provider_id, title, duration_minutes, price, description)
VALUES
  (1, 1, 'General Health Consultation', 30, 65.00,
   'Comprehensive physical examination, prescription renewal, and chronic care triage.'),
  (2, 1, 'Routine Bloodwork & Lab Review', 20, 45.00,
   'Discussion of lipid profile, metabolic panel, and diagnostic next steps.'),
  (3, 2, 'ECG & Cardiovascular Triage', 45, 130.00,
   '12-lead resting electrocardiogram, arterial blood pressure check, and symptom review.'),
  (4, 3, 'Pediatric Wellness Check', 30, 75.00,
   'Developmental milestones assessment, standard immunizations, and growth tracking.'),
  (5, 4, 'Full Body Skin Exam & Lesion Check', 25, 90.00,
   'Dermoscopic evaluation of suspicious moles, rashes, and cutaneous lesions.')
ON DUPLICATE KEY UPDATE
  provider_id = VALUES(provider_id),
  title = VALUES(title),
  duration_minutes = VALUES(duration_minutes),
  price = VALUES(price),
  description = VALUES(description);

INSERT IGNORE INTO time_slots (provider_id, slot_date, start_time, end_time, is_booked)
SELECT
  p.id,
  dates.slot_date,
  times.start_time,
  ADDTIME(times.start_time, '00:30:00'),
  0
FROM providers AS p
CROSS JOIN (
  SELECT CURRENT_DATE AS slot_date
  UNION ALL
  SELECT DATE_ADD(CURRENT_DATE, INTERVAL 1 DAY)
) AS dates
CROSS JOIN (
  SELECT TIME('09:00:00') AS start_time UNION ALL
  SELECT TIME('09:30:00') UNION ALL
  SELECT TIME('10:00:00') UNION ALL
  SELECT TIME('10:30:00') UNION ALL
  SELECT TIME('11:00:00') UNION ALL
  SELECT TIME('11:30:00') UNION ALL
  SELECT TIME('14:00:00') UNION ALL
  SELECT TIME('14:30:00') UNION ALL
  SELECT TIME('15:00:00') UNION ALL
  SELECT TIME('15:30:00') UNION ALL
  SELECT TIME('16:00:00') UNION ALL
  SELECT TIME('16:30:00')
) AS times;
