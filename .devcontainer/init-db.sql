-- Exécuté une seule fois, à l'initialisation du volume : la base `erp` est créée par
-- POSTGRES_DB, on ajoute la base de test.
CREATE DATABASE erp_test OWNER erp;
