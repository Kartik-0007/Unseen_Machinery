CREATE DATABASE IF NOT EXISTS unseen_machinery CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE unseen_machinery;

CREATE TABLE IF NOT EXISTS departments (
  department_id INT AUTO_INCREMENT PRIMARY KEY,
  department_name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS users (
  user_id INT AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(120) NOT NULL,
  email VARCHAR(160) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('employee','approver','admin') NOT NULL,
  department_id INT NULL,
  employee_id VARCHAR(50) NULL,
  availability TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_user_department FOREIGN KEY (department_id) REFERENCES departments(department_id)
);

CREATE TABLE IF NOT EXISTS person_records (
  person_id INT AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(160) NOT NULL,
  employee_id VARCHAR(50) NULL,
  email VARCHAR(160) NULL,
  department_id INT NULL,
  phone_number VARCHAR(30) NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_person_department FOREIGN KEY (department_id) REFERENCES departments(department_id),
  INDEX idx_person_name (full_name)
);

CREATE TABLE IF NOT EXISTS requests (
  request_id INT AUTO_INCREMENT PRIMARY KEY,
  requester_id INT NOT NULL,
  description TEXT NOT NULL,
  category VARCHAR(100) NULL,
  item VARCHAR(160) NULL,
  quantity INT NULL,
  purpose VARCHAR(255) NULL,
  priority VARCHAR(30) DEFAULT 'Normal',
  department_id INT NULL,
  status VARCHAR(40) NOT NULL DEFAULT 'Submitted',
  current_owner_id INT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_requester FOREIGN KEY (requester_id) REFERENCES users(user_id),
  CONSTRAINT fk_request_department FOREIGN KEY (department_id) REFERENCES departments(department_id),
  CONSTRAINT fk_request_owner FOREIGN KEY (current_owner_id) REFERENCES users(user_id),
  INDEX idx_request_status (status)
);

CREATE TABLE IF NOT EXISTS assignments (
  assignment_id INT AUTO_INCREMENT PRIMARY KEY,
  request_id INT NOT NULL,
  approver_id INT NOT NULL,
  assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  reassignment_reason VARCHAR(255) NULL,
  CONSTRAINT fk_assignment_request FOREIGN KEY (request_id) REFERENCES requests(request_id),
  CONSTRAINT fk_assignment_approver FOREIGN KEY (approver_id) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS approval_history (
  history_id INT AUTO_INCREMENT PRIMARY KEY,
  request_id INT NOT NULL,
  actor_id INT NULL,
  action VARCHAR(80) NOT NULL,
  comments TEXT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_history_request FOREIGN KEY (request_id) REFERENCES requests(request_id),
  CONSTRAINT fk_history_actor FOREIGN KEY (actor_id) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS duplicate_alerts (
  alert_id INT AUTO_INCREMENT PRIMARY KEY,
  new_person_name VARCHAR(160) NOT NULL,
  existing_person_id INT NOT NULL,
  similarity_score DECIMAL(5,2) NOT NULL,
  match_reason VARCHAR(255) NULL,
  verification_status ENUM('Pending','Confirmed Duplicate','Not Duplicate') DEFAULT 'Pending',
  verified_by INT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_alert_person FOREIGN KEY (existing_person_id) REFERENCES person_records(person_id),
  CONSTRAINT fk_alert_verifier FOREIGN KEY (verified_by) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS audit_logs (
  log_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NULL,
  action VARCHAR(160) NOT NULL,
  entity_type VARCHAR(80) NULL,
  entity_id INT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users(user_id)
);
