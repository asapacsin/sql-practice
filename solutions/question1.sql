SELECT DISTINCT
    e.employee_id,
    e.name,
    TIMESTAMPDIFF(YEAR, e.birth_date, '2026-12-07') AS age,
    d.department_name
FROM employees AS e
JOIN departments AS d ON d.department_id = e.department_id
JOIN languages AS l1 ON l1.employee_id = e.employee_id
JOIN languages AS l2 ON l2.employee_id = e.employee_id
WHERE l1.language = 'English'
  AND l1.proficiency = 'Fluent'
  AND l2.language = 'Japanese'
  AND l2.proficiency = 'Fluent'
  AND TIMESTAMPDIFF(YEAR, e.birth_date, '2026-12-07') >= 25
  AND d.department_name = 'IT'
ORDER BY age DESC;
