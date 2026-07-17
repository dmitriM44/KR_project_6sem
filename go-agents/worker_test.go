// file: go-agents/worker_test.go
package main

import (
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestWorkerClassification(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-doc-*.txt")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())

	if _, err := tmpFile.WriteString("This is an invoice for payment services"); err != nil {
		t.Fatal(err)
	}
	tmpFile.Close()

	jobs := make(chan DocumentJob, 1)
	results := make(chan ProcessedResult, 1)

	go worker(0, jobs, results)

	jobs <- DocumentJob{DocumentID: 1, FilePath: tmpFile.Name()}
	close(jobs)

	select {
	case res := <-results:
		if res.Status != "classified" {
			t.Errorf("expected status 'classified', got '%s'", res.Status)
		}
		if res.DocumentID != 1 {
			t.Errorf("expected DocumentID 1, got %d", res.DocumentID)
		}
		if res.ClassificationType != "invoice" {
			t.Errorf("expected type 'invoice', got '%s'", res.ClassificationType)
		}
		if res.Confidence < 0.88 || res.Confidence > 0.99 {
			t.Errorf("confidence out of range: %f", res.Confidence)
		}
		if res.OcrText == "" {
			t.Error("expected non-empty OcrText")
		}
		if res.AssignedTo != "accounting@company.com" {
			t.Errorf("expected assigned_to 'accounting@company.com', got '%s'", res.AssignedTo)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("timeout: no result received from worker")
	}
}

func TestClassifyByText(t *testing.T) {
	docType, conf := classify("This is a contract agreement between parties", "doc.txt")
	if docType != "contract" {
		t.Errorf("expected 'contract', got '%s'", docType)
	}
	if conf < 0.88 || conf > 0.99 {
		t.Errorf("confidence out of range: %f", conf)
	}
}

func TestClassifyByFilename(t *testing.T) {
	docType, conf := classify("some random content", "invoice_march.pdf")
	if docType != "invoice" {
		t.Errorf("expected 'invoice', got '%s'", docType)
	}
	if conf < 0.75 || conf > 0.89 {
		t.Errorf("confidence out of range: %f", conf)
	}
}

func TestClassifyUnknown(t *testing.T) {
	docType, _ := classify("just some random text", "abc.xyz")
	if docType != "other" {
		t.Errorf("expected 'other', got '%s'", docType)
	}
}

func TestOCR_MissingFile(t *testing.T) {
	text := simulateOCR("/nonexistent/path/file.txt")
	if text == "" {
		t.Fatal("expected non-empty ocr_text for missing file")
	}
	_, conf := classify(text, filepath.Base("/nonexistent/path/file.txt"))
	if conf < 0.70 {
		t.Errorf("confidence too low for fallback: %f", conf)
	}
}

func TestOCR_BinaryFile(t *testing.T) {
	tmpFile, err := os.CreateTemp("", "test-*.pdf")
	if err != nil {
		t.Fatal(err)
	}
	defer os.Remove(tmpFile.Name())
	tmpFile.Write([]byte("%PDF-1.4 fake content"))
	tmpFile.Close()

	text := simulateOCR(tmpFile.Name())
	if text == "" {
		t.Fatal("expected non-empty ocr_text for binary file")
	}
}

func TestAssignOwner(t *testing.T) {
	tests := []struct {
		input string
		want  string
	}{
		{"invoice", "accounting@company.com"},
		{"contract", "legal@company.com"},
		{"report", "management@company.com"},
		{"other", "general@company.com"},
		{"", "general@company.com"},
	}
	for _, tt := range tests {
		got := assignOwner(tt.input)
		if got != tt.want {
			t.Errorf("assignOwner(%q) = %q, want %q", tt.input, got, tt.want)
		}
	}
}
