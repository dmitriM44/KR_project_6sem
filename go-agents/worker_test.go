// file: go-agents/worker_test.go
package main

import (
	"archive/zip"
	"context"
	"encoding/json"
	"os"
	"strings"
	"testing"
	"time"
)

func createTempInvoiceFile() (*os.File, error) {
	f, err := os.CreateTemp("", "test-invoice-*.txt")
	if err != nil {
		return nil, err
	}
	f.WriteString("Счёт на оплату №123 от 01.01.2026 на сумму 50000 руб НДС оплату")
	f.Close()
	return os.Open(f.Name())
}

func createTempContractFile() (*os.File, error) {
	f, err := os.CreateTemp("", "test-contract-*.txt")
	if err != nil {
		return nil, err
	}
	f.WriteString("Договор поставки между сторонами obligations terms")
	f.Close()
	return os.Open(f.Name())
}

func removeTempFile(path string) {
	os.Remove(path)
}

func timeoutCh() <-chan time.Time {
	return time.After(3 * time.Second)
}

func TestWorkerClassification(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-doc-*.txt")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())

	if _, err := tmpFile.WriteString("Счёт на оплату №123 от 01.01.2026 на сумму 50000 руб НДС"); err != nil {
		t.Fatal(err)
	}
	tmpFile.Close()

	jobs := make(chan DocumentJob, 1)
	results := make(chan ProcessedResult, 1)

	go worker(context.Background(), 0, jobs, results, nil)

	jobs <- DocumentJob{
		DocumentID:  "550e8400-e29b-41d4-a716-446655440000",
		CompanyOgrn: "1027700132195",
		FilePath:    tmpFile.Name(),
	}
	close(jobs)

	select {
	case res := <-results:
		if res.Status != "awaiting_signature" {
			t.Errorf("expected status 'awaiting_signature', got '%s'", res.Status)
		}
		if res.DocumentID != "550e8400-e29b-41d4-a716-446655440000" {
			t.Errorf("expected DocumentID UUID, got '%s'", res.DocumentID)
		}
		if res.DocType != "invoice" {
			t.Errorf("expected type 'invoice', got '%s'", res.DocType)
		}
		if res.Confidence < 0.80 || res.Confidence > 0.99 {
			t.Errorf("confidence out of range: %f", res.Confidence)
		}
		if res.ExtractedText == "" {
			t.Error("expected non-empty ExtractedText")
		}
		if res.Keywords == "" {
			t.Error("expected non-empty Keywords")
		}
	case <-time.After(2 * time.Second):
		t.Fatal("timeout: no result received from worker")
	}
}

func TestWorkerNoExecutor(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-no-exec-*.txt")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())
	tmpFile.WriteString("Договор поставки №456 от 15.03.2026")
	tmpFile.Close()

	jobs := make(chan DocumentJob, 1)
	results := make(chan ProcessedResult, 1)

	go worker(context.Background(), 0, jobs, results, nil)

	jobs <- DocumentJob{
		DocumentID:  "660e8400-e29b-41d4-a716-446655440001",
		CompanyOgrn: "1027700132195",
		FilePath:    tmpFile.Name(),
	}
	close(jobs)

	select {
	case res := <-results:
		if res.ExecutorID != "" {
			t.Errorf("expected empty executor (no DB), got '%s'", res.ExecutorID)
		}
		if res.DocType != "contract" {
			t.Errorf("expected 'contract', got '%s'", res.DocType)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("timeout")
	}
}

func TestClassifyByText(t *testing.T) {
	docType, conf := classify("Договор поставки между сторонами obligation terms", "doc.txt")
	if docType != "contract" {
		t.Errorf("expected 'contract', got '%s'", docType)
	}
	if conf < 0.80 || conf > 0.99 {
		t.Errorf("confidence out of range: %f", conf)
	}
}

func TestClassifyByFilename(t *testing.T) {
	docType, conf := classify("some random content", "invoice_march.pdf")
	if docType != "invoice" {
		t.Errorf("expected 'invoice', got '%s'", docType)
	}
	if conf < 0.80 || conf > 0.99 {
		t.Errorf("confidence out of range: %f", conf)
	}
}

func TestClassifyUnknown(t *testing.T) {
	docType, _ := classify("just some random text without keywords", "abc.xyz")
	if docType != "other" {
		t.Errorf("expected 'other', got '%s'", docType)
	}
}

func TestClassifyInvoiceSpecific(t *testing.T) {
	docType, conf := classify("Счёт-Фактура №123 от 01.07.2026 НДС 20% сумма 100000", "chet_f.pdf")
	if docType != "invoice" {
		t.Errorf("expected 'invoice', got '%s'", docType)
	}
	if conf < 0.80 || conf > 0.99 {
		t.Errorf("confidence out of range: %f", conf)
	}
}

func TestOCR_MissingFile(t *testing.T) {
	text := ExtractText("/nonexistent/path/file.txt")
	if text == "" {
		t.Fatal("expected non-empty text for missing file")
	}
}

func TestOCR_TextFile(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-*.txt")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())
	tmpFile.WriteString("Hello world test content")
	tmpFile.Close()

	text := ExtractText(tmpFile.Name())
	if text != "Hello world test content" {
		t.Errorf("unexpected text: %s", text)
	}
}

func TestExtractKeywords(t *testing.T) {
	text := "Договор поставки между ООО Ромашка и ИП Иванов о поставке товара product delivery"
	keywords := ExtractKeywords(text)

	if keywords == "" {
		t.Fatal("expected non-empty keywords")
	}

	words := strings.Split(keywords, ", ")
	if len(words) > 20 {
		t.Errorf("too many keywords: %d", len(words))
	}

	lower := strings.ToLower(keywords)
	stopWordsPresent := false
	for _, sw := range []string{" и ", " в ", " на ", " the ", " and ", " for ", " that ", " this "} {
		if strings.Contains(lower, sw) {
			stopWordsPresent = true
			break
		}
	}
	if stopWordsPresent {
		t.Errorf("stop words found in keywords: %s", keywords)
	}
}

func TestExtractKeywords_Empty(t *testing.T) {
	keywords := ExtractKeywords("")
	if keywords != "" {
		t.Errorf("expected empty keywords for empty text, got '%s'", keywords)
	}
}

func TestExtractKeywords_Garbage(t *testing.T) {
	garbage := "xml, rels, word, 6kk, yӛ, dxcu, content, types, mtp6j, 茯, nħ, bʜ, q6w, d7dz"
	keywords := ExtractKeywords(garbage)
	if keywords != "" {
		t.Errorf("expected empty keywords for garbage input, got '%s'", keywords)
	}
}

func TestExtractText_ImageFallback(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-*.png")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())
	tmpFile.Write([]byte("fake png content"))
	tmpFile.Close()

	text := ExtractText(tmpFile.Name())
	if text == "" {
		t.Fatal("expected non-empty text")
	}
}

func TestExtractText_PDFNoTools(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-*.pdf")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())
	tmpFile.Write([]byte("%PDF-1.4 fake"))
	tmpFile.Close()

	text := ExtractText(tmpFile.Name())
	if text == "" {
		t.Fatal("expected non-empty text")
	}
}

func TestExtractText_CSV(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-*.csv")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())
	tmpFile.WriteString("name,value\ntest,123")
	tmpFile.Close()

	text := ExtractText(tmpFile.Name())
	if !strings.Contains(text, "name,value") {
		t.Errorf("expected CSV content, got: %s", text)
	}
}

func TestExtractText_DOCX(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-*.docx")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())
	tmpFile.Write([]byte("fake docx content"))
	tmpFile.Close()

	text := ExtractText(tmpFile.Name())
	if text != "" {
		t.Errorf("expected empty text for invalid docx, got: %s", text)
	}
}

func TestExtractText_DOC(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-*.doc")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())
	tmpFile.Write([]byte("fake doc content"))
	tmpFile.Close()

	text := ExtractText(tmpFile.Name())
	if text == "" {
		t.Fatal("expected non-empty text for .doc fallback")
	}
}

func TestDocumentJobJSON(t *testing.T) {
	job := DocumentJob{
		DocumentID:  "550e8400-e29b-41d4-a716-446655440000",
		CompanyOgrn: "1027700132195",
		FilePath:    "/uploads/test.pdf",
	}

	if job.DocumentID == "" {
		t.Error("DocumentID should not be empty")
	}

	data := []byte(`{"document_id":"abc-123","company_ogrn":"123","file_path":"/tmp/x.pdf"}`)
	var parsed DocumentJob
	if err := json.Unmarshal(data, &parsed); err != nil {
		t.Fatalf("unmarshal error: %v", err)
	}
	if parsed.DocumentID != "abc-123" {
		t.Errorf("expected 'abc-123', got '%s'", parsed.DocumentID)
	}
	if parsed.CompanyOgrn != "123" {
		t.Errorf("expected '123', got '%s'", parsed.CompanyOgrn)
	}
}

func TestProcessedResultJSON(t *testing.T) {
	result := ProcessedResult{
		DocumentID:    "550e8400-e29b-41d4-a716-446655440000",
		Status:        "awaiting_signature",
		DocType:       "invoice",
		Confidence:    0.95,
		ExtractedText: "Счёт на оплату",
		ExecutorID:    "660e8400-e29b-41d4-a716-446655440001",
		Keywords:      "счёт, оплата",
	}

	data, err := json.Marshal(result)
	if err != nil {
		t.Fatalf("marshal error: %v", err)
	}

	str := string(data)
	if !strings.Contains(str, `"document_id"`) {
		t.Error("missing document_id in JSON")
	}
	if !strings.Contains(str, `"doc_type"`) {
		t.Error("missing doc_type in JSON")
	}
	if !strings.Contains(str, `"executor_id"`) {
		t.Error("missing executor_id in JSON")
	}
	if !strings.Contains(str, `"keywords"`) {
		t.Error("missing keywords in JSON")
	}
	if !strings.Contains(str, `"awaiting_signature"`) {
		t.Error("missing awaiting_signature in JSON")
	}
	if strings.Contains(str, `"classification_type"`) {
		t.Error("old field classification_type should not exist")
	}
	if strings.Contains(str, `"assigned_to"`) {
		t.Error("old field assigned_to should not exist")
	}
}

func TestExtractText_DOCX_Valid(t *testing.T) {
	tmpDir, err := os.MkdirTemp("", "docx-test-*")
	if err != nil {
		t.Fatal(err)
	}
	defer os.RemoveAll(tmpDir)

	docxPath := tmpDir + "/test.docx"

	f, err := os.Create(docxPath)
	if err != nil {
		t.Fatal(err)
	}

	zw := zip.NewWriter(f)
	w, err := zw.Create("word/document.xml")
	if err != nil {
		f.Close()
		t.Fatal(err)
	}
	xmlContent := `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Hello World from DOCX</w:t></w:r></w:p>
    <w:p><w:r><w:t>Second paragraph text</w:t></w:r></w:p>
  </w:body>
</w:document>`
	w.Write([]byte(xmlContent))
	zw.Close()
	f.Close()

	text := ExtractText(docxPath)
	if text == "" {
		t.Fatal("expected non-empty text from valid docx")
	}
	if !strings.Contains(text, "Hello World from DOCX") {
		t.Errorf("expected 'Hello World from DOCX' in text, got: %s", text)
	}
	if !strings.Contains(text, "Second paragraph text") {
		t.Errorf("expected 'Second paragraph text' in text, got: %s", text)
	}
}

func TestExtractText_DOCX_Empty(t *testing.T) {
	tmpDir, err := os.MkdirTemp("", "docx-empty-*")
	if err != nil {
		t.Fatal(err)
	}
	defer os.RemoveAll(tmpDir)

	docxPath := tmpDir + "/empty.docx"
	f, err := os.Create(docxPath)
	if err != nil {
		t.Fatal(err)
	}

	zw := zip.NewWriter(f)
	w, err := zw.Create("word/document.xml")
	if err != nil {
		f.Close()
		t.Fatal(err)
	}
	w.Write([]byte(`<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body></w:body></w:document>`))
	zw.Close()
	f.Close()

	text := ExtractText(docxPath)
	if text != "" {
		t.Errorf("expected empty text for docx with no <w:t> elements, got: %s", text)
	}
}

func TestExtractKeywords_InvalidWords(t *testing.T) {
	garbage := "xml rels content types 6kk ybek dxcu mtp6j茯 nħbʜ q6w d7dz"
	keywords := ExtractKeywords(garbage)
	if keywords != "" {
		t.Errorf("expected empty keywords for garbage, got: '%s'", keywords)
	}
}

func TestExtractKeywords_ValidWords(t *testing.T) {
	text := "Договор поставки товара между компаниями ООО Ромашка и ООО Ромашка и ИП Иванов поставка товара"
	keywords := ExtractKeywords(text)
	if keywords == "" {
		t.Fatal("expected non-empty keywords")
	}

	words := strings.Split(keywords, ", ")
	if len(words) < 3 {
		t.Errorf("expected at least 3 keywords, got %d: %s", len(words), keywords)
	}

	lower := strings.ToLower(keywords)
	for _, sw := range []string{" и ", " в ", " на "} {
		if strings.Contains(lower, sw) {
			t.Errorf("stop word found in keywords: %s", keywords)
		}
	}
}

func TestExtractKeywords_FrequencySorting(t *testing.T) {
	text := "поставка товара поставка поставка документ поставка товара"
	keywords := ExtractKeywords(text)
	if keywords == "" {
		t.Fatal("expected non-empty keywords")
	}

	words := strings.Split(keywords, ", ")
	if len(words) < 1 {
		t.Fatal("expected at least 1 keyword")
	}

	if words[0] != "поставка" {
		t.Errorf("expected most frequent word 'поставка' first, got '%s'", words[0])
	}
}

func TestExtractKeywords_ShortWordsFiltered(t *testing.T) {
	text := "ООО Ромашка поставка товара между компаниями"
	keywords := ExtractKeywords(text)

	if strings.Contains(keywords, "ООО") {
		t.Errorf("short word 'ООО' should be filtered, got: %s", keywords)
	}
}

func TestClassify_AllDocTypes(t *testing.T) {
	tests := []struct {
		name     string
		text     string
		expected string
	}{
		{"invoice", "счёт-фактура оплата НДС сумма", "invoice"},
		{"contract", "договор обязательства стороны соглашение", "contract"},
		{"act", "акт выполненных работ акт оказанных услуг", "act"},
		{"waybill", "товарная накладная перевозка груз отправитель", "waybill"},
		{"order", "приказываю распоряжение руководитель директор", "order"},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			docType, conf := classify(tt.text, "doc.txt")
			if docType != tt.expected {
				t.Errorf("expected '%s', got '%s'", tt.expected, docType)
			}
			if conf < 0.80 || conf > 0.99 {
				t.Errorf("confidence out of range: %f", conf)
			}
		})
	}
}

func TestExtractText_UnknownExtension(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-*.xyz")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())
	tmpFile.WriteString("custom format content here")
	tmpFile.Close()

	text := ExtractText(tmpFile.Name())
	if !strings.Contains(text, "custom format content here") {
		t.Errorf("expected custom content, got: %s", text)
	}
}

func TestExtractText_LargeTextFile(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-large-*.txt")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())

	bigText := strings.Repeat("Lorem ipsum dolor sit amet test content ", 500)
	tmpFile.WriteString(bigText)
	tmpFile.Close()

	text := ExtractText(tmpFile.Name())
	if len(text) == 0 {
		t.Fatal("expected non-empty text")
	}

	if len(text) > 8192 {
		t.Errorf("text should be truncated to 8192 bytes, got %d", len(text))
	}
}
