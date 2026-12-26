-- Tomorrow's schedule by technician, using PostgreSQL's configured timezone.
-- All seed times are local service times (Asia/Kolkata for this scenario).
SELECT t.name AS technician, s.service_date, s.slot,
       c.name AS customer, v.appliance, v.status, v.reason
FROM schedule s
JOIN technicians t ON t.id = s.technician_id
JOIN visits v ON v.id = s.visit_id
JOIN customers c ON c.id = v.customer_id
WHERE s.service_date = CURRENT_DATE + 1
ORDER BY t.name, s.slot;

-- Pending operational exceptions; opted-out customers require non-call handling.
SELECT id, customer_id, status, reason
FROM visits
WHERE status IN ('human_review', 'opted_out');

-- Monitor the retryable audit backlog.
SELECT count(*) AS undelivered_documents FROM audit_outbox WHERE delivered = false;
