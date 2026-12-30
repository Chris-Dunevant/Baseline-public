SELECT issue, COUNT(*) AS observations, MIN(season) AS earliest, MAX(season) AS latest
FROM v_quality GROUP BY issue ORDER BY observations DESC;
