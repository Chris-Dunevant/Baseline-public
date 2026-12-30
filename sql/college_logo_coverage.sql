SELECT a.season,count(*) AS pathway_rows,count(a.logo) AS rows_with_logo,count(DISTINCT a.school) AS schools,count(DISTINCT CASE WHEN a.logo IS NOT NULL THEN a.school END) AS schools_with_logo FROM v_college_media a GROUP BY a.season
UNION ALL SELECT 'Total',count(*),count(logo),count(DISTINCT school),count(DISTINCT CASE WHEN logo IS NOT NULL THEN school END) FROM v_college_media;
