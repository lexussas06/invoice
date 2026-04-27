/*
Run this script first in SSMS.
It creates the local SQL Server database for SasTech invoices.
*/

IF DB_ID(N'SasTechInvoices') IS NULL
BEGIN
    CREATE DATABASE SasTechInvoices;
END;
GO

USE SasTechInvoices;
GO

PRINT 'Database SasTechInvoices is ready.';
GO
