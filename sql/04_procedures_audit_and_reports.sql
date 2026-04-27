/*
Third script:
- adds stored procedures for transactional invoice writes
- keeps login audit write helper
- adds monthly reporting view by invoice type
*/

USE SasTechInvoices;
GO

CREATE OR ALTER PROCEDURE dbo.usp_log_login
    @user_id INT,
    @username NVARCHAR(100),
    @computer_name NVARCHAR(150),
    @location NVARCHAR(200)
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.login_audit (user_id, username, computer_name, location, login_time)
    VALUES (@user_id, @username, @computer_name, @location, SYSUTCDATETIME());
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_create_invoice_header
    @invoice_number NVARCHAR(50),
    @customer_name NVARCHAR(200),
    @customer_email NVARCHAR(200) = NULL,
    @customer_address NVARCHAR(500) = NULL,
    @description NVARCHAR(MAX) = NULL,
    @invoice_type NVARCHAR(100),
    @subtotal_amount DECIMAL(18,2),
    @tax_rate DECIMAL(9,2),
    @tax_amount DECIMAL(18,2),
    @total_amount DECIMAL(18,2),
    @created_by NVARCHAR(100),
    @computer_name NVARCHAR(150),
    @location NVARCHAR(200),
    @login_time DATETIME2(0) = NULL,
    @invoice_id INT OUTPUT
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.invoices
    (
        invoice_number, customer_name, customer_email, customer_address, description,
        invoice_type, subtotal_amount, tax_rate, tax_amount, total_amount,
        created_by, computer_name, location, login_time
    )
    VALUES
    (
        @invoice_number, @customer_name, @customer_email, @customer_address, @description,
        @invoice_type, @subtotal_amount, @tax_rate, @tax_amount, @total_amount,
        @created_by, @computer_name, @location, @login_time
    );

    SET @invoice_id = CAST(SCOPE_IDENTITY() AS INT);
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_add_invoice_item
    @invoice_id INT,
    @item_description NVARCHAR(500),
    @quantity DECIMAL(18,2),
    @unit_rate DECIMAL(18,2),
    @line_total DECIMAL(18,2)
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.invoice_items (invoice_id, item_description, quantity, unit_rate, line_total)
    VALUES (@invoice_id, @item_description, @quantity, @unit_rate, @line_total);
END;
GO

CREATE OR ALTER VIEW dbo.vw_monthly_invoice_type_summary
AS
SELECT
    CAST(DATEFROMPARTS(YEAR(created_at), MONTH(created_at), 1) AS DATE) AS month_start,
    invoice_type,
    COUNT(*) AS invoice_count,
    SUM(subtotal_amount) AS subtotal_sum,
    SUM(tax_amount) AS tax_sum,
    SUM(total_amount) AS total_sum
FROM dbo.invoices
GROUP BY YEAR(created_at), MONTH(created_at), invoice_type;
GO

PRINT 'Script 04 completed: procedures + audit + report view ready.';
GO
