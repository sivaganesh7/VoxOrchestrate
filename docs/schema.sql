-- Generated from SQLAlchemy metadata. PostgreSQL dialect.

CREATE TABLE audit_outbox (
	id VARCHAR NOT NULL, 
	document JSON NOT NULL, 
	delivered BOOLEAN NOT NULL, 
	PRIMARY KEY (id)
)

;

CREATE TABLE customers (
	id VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	phone VARCHAR NOT NULL, 
	do_not_call BOOLEAN NOT NULL, 
	PRIMARY KEY (id)
)

;

CREATE TABLE technicians (
	id VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	skills JSON NOT NULL, 
	PRIMARY KEY (id)
)

;

CREATE TABLE visits (
	id VARCHAR NOT NULL, 
	customer_id VARCHAR NOT NULL, 
	service_date DATE NOT NULL, 
	appliance VARCHAR NOT NULL, 
	status VARCHAR NOT NULL, 
	details JSON, 
	reason VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_id) REFERENCES customers (id)
)

;

CREATE TABLE call_responses (
	event_id VARCHAR NOT NULL, 
	visit_id VARCHAR NOT NULL, 
	request JSON NOT NULL, 
	outcome JSON NOT NULL, 
	PRIMARY KEY (event_id), 
	FOREIGN KEY(visit_id) REFERENCES visits (id)
)

;

CREATE TABLE schedule (
	visit_id VARCHAR NOT NULL, 
	technician_id VARCHAR NOT NULL, 
	service_date DATE NOT NULL, 
	slot VARCHAR NOT NULL, 
	PRIMARY KEY (visit_id), 
	CONSTRAINT uq_technician_slot UNIQUE (technician_id, service_date, slot), 
	FOREIGN KEY(visit_id) REFERENCES visits (id), 
	FOREIGN KEY(technician_id) REFERENCES technicians (id)
)

;

CREATE TABLE waiting_list (
	visit_id VARCHAR NOT NULL, 
	position INTEGER NOT NULL, 
	available_slots JSON NOT NULL, 
	preconsented BOOLEAN NOT NULL, 
	PRIMARY KEY (visit_id), 
	FOREIGN KEY(visit_id) REFERENCES visits (id)
)

;