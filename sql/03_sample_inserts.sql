/*
Optional sample data script for local testing in SSMS.
Run after 01 and 02 scripts.
*/

USE SasTechInvoices;
GO

-- Sample customer
IF NOT EXISTS (SELECT 1 FROM dbo.customers WHERE name = N'Acme Print House')
BEGIN
    INSERT INTO dbo.customers (name, email, phone, address)
    VALUES (N'Acme Print House', N'accounts@acme.co.za', N'+27 53 000 0000', N'12 Main Road, Kimberley');
END;
GO

-- Sample invoice header
IF NOT EXISTS (SELECT 1 FROM dbo.invoices WHERE invoice_number = N'SAS-2026-0001')
BEGIN
    INSERT INTO dbo.invoices
    (
        invoice_number, customer_name, customer_email, customer_address, description, invoice_type,
        subtotal_amount, tax_rate, tax_amount, total_amount, created_by, computer_name, location, login_time
    )
    VALUES
    (
        N'SAS-2026-0001',
        N'Acme Print House',
        N'accounts@acme.co.za',
        N'12 Main Road, Kimberley',
        N'Please add the invoice number to payment transfer.',
        N'printing',
        1000.00,
        15.00,
        150.00,
        1150.00,
        N'admin',
        N'ADMIN-PC',
        N'Head Office',
        SYSUTCDATETIME()
    );
END;
GO

DECLARE @InvoiceId INT;
SELECT @InvoiceId = id FROM dbo.invoices WHERE invoice_number = N'SAS-2026-0001';

IF @InvoiceId IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM dbo.invoice_items WHERE invoice_id = @InvoiceId)
BEGIN
    INSERT INTO dbo.invoice_items (invoice_id, item_description, quantity, unit_rate, line_total)
    VALUES
        (@InvoiceId, N'Business cards design + print', 2.00, 250.00, 500.00),
        (@InvoiceId, N'Flyers A5 full color', 1.00, 500.00, 500.00);
END;
GO

PRINT 'Sample data inserted (if not already present).';
GO
