// file: go-agents/worker.go
package main

import (
	"encoding/json"
	"fmt"
	"log"
	"math/rand"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/nats-io/nats.go"
)

type DocumentJob struct {
	DocumentID int    `json:"document_id"`
	FilePath   string `json:"file_path"`
}

type ProcessedResult struct {
	DocumentID         int     `json:"document_id"`
	Status             string  `json:"status"`
	ClassificationType string  `json:"classification_type"`
	Confidence         float64 `json:"confidence"`
	OcrText            string  `json:"ocr_text"`
	AssignedTo         string  `json:"assigned_to"`
}

var assigneeRules = map[string]string{
	"invoice":  "accounting@company.com",
	"contract": "legal@company.com",
	"report":   "management@company.com",
}

func assignOwner(classificationType string) string {
	if owner, ok := assigneeRules[classificationType]; ok {
		return owner
	}
	return "general@company.com"
}

const maxOCRBytes = 4096

var textExtensions = map[string]bool{
	".txt": true,
	".md":  true,
	".csv": true,
	".log": true,
}

var binaryExtensions = map[string]bool{
	".pdf":  true,
	".doc":  true,
	".docx": true,
}

var classificationRules = []struct {
	keywords []string
	docType  string
}{
	{[]string{"invoice", "счёт", "счет", "оплата", "payment"}, "invoice"},
	{[]string{"contract", "договор", "соглашение", "agreement"}, "contract"},
	{[]string{"report", "отчёт", "отчет", "доклад", "summary"}, "report"},
}

func classify(text string, filename string) (string, float64) {
	lower := strings.ToLower(text)
	for _, rule := range classificationRules {
		for _, kw := range rule.keywords {
			if strings.Contains(lower, kw) {
				conf := 0.88 + rand.Float64()*0.11
				return rule.docType, conf
			}
		}
	}

	nameLower := strings.ToLower(filename)
	for _, rule := range classificationRules {
		for _, kw := range rule.keywords {
			if strings.Contains(nameLower, kw) {
				conf := 0.75 + rand.Float64()*0.14
				return rule.docType, conf
			}
		}
	}

	conf := 0.70 + rand.Float64()*0.15
	return "other", conf
}

func simulateOCR(filePath string) string {
	ext := strings.ToLower(filepath.Ext(filePath))
	log.Printf("[OCR] reading file: %s (ext=%s)", filePath, ext)

	data, err := os.ReadFile(filePath)
	if err != nil {
		base := filepath.Base(filePath)
		msg := fmt.Sprintf("[OCR] file read error for %s: %v", base, err)
		log.Printf("[OCR] error: %s", msg)
		return msg
	}

	if len(data) > maxOCRBytes {
		data = data[:maxOCRBytes]
	}

	if binaryExtensions[ext] {
		msg := fmt.Sprintf("[OCR] binary file %s (%d bytes) — text extraction not yet implemented", filepath.Base(filePath), len(data))
		log.Printf("[OCR] binary placeholder: %s", msg)
		return msg
	}

	if textExtensions[ext] {
		log.Printf("[OCR] text file read OK: %d bytes", len(data))
		return string(data)
	}

	log.Printf("[OCR] unknown ext %s, reading as text: %d bytes", ext, len(data))
	return string(data)
}

func worker(id int, jobs <-chan DocumentJob, results chan<- ProcessedResult) {
	for job := range jobs {
		delay := time.Duration(rand.Intn(2)+1) * 100 * time.Millisecond
		time.Sleep(delay)

		log.Printf("[worker %d] processing doc %d, file=%s", id, job.DocumentID, job.FilePath)

		ocrText := simulateOCR(job.FilePath)
		log.Printf("[worker %d] OCR done: %d chars", id, len(ocrText))

		docType, conf := classify(ocrText, filepath.Base(job.FilePath))
		owner := assignOwner(docType)
		log.Printf("[worker %d] classified doc %d as %s (%.2f) → %s", id, job.DocumentID, docType, conf, owner)

		result := ProcessedResult{
			DocumentID:         job.DocumentID,
			Status:             "classified",
			ClassificationType: docType,
			Confidence:         conf,
			OcrText:            ocrText,
			AssignedTo:         owner,
		}
		results <- result
	}
}

func StartWorkerPool(nc *nats.Conn, numWorkers int) {
	jobs := make(chan DocumentJob, 100)
	results := make(chan ProcessedResult, 100)

	for i := 0; i < numWorkers; i++ {
		go worker(i, jobs, results)
	}

	go func() {
		for res := range results {
			payload, err := json.Marshal(res)
			if err != nil {
				log.Printf("[pool] marshal error: %v", err)
				continue
			}
			log.Printf("[pool] publishing to document.processed: doc %d", res.DocumentID)
			if err := nc.Publish("document.processed", payload); err != nil {
				log.Printf("[pool] publish document.processed error: %v", err)
			}
			if err := nc.Publish("docs.classified", payload); err != nil {
				log.Printf("[pool] publish docs.classified error: %v", err)
			}
			log.Printf("[pool] publish OK for doc %d", res.DocumentID)
		}
	}()

	handleMsg := func(m *nats.Msg) {
		log.Printf("[NATS] received message on %s: %s", m.Subject, string(m.Data))
		var job DocumentJob
		if err := json.Unmarshal(m.Data, &job); err != nil {
			log.Printf("[pool] unmarshal error: %v", err)
			return
		}
		if job.DocumentID == 0 {
			log.Printf("[pool] skipping job with no document_id")
			return
		}
		log.Printf("[pool] queued doc %d (file=%s)", job.DocumentID, job.FilePath)
		jobs <- job
	}

	sub1, err := nc.Subscribe("document.uploaded", handleMsg)
	if err != nil {
		log.Printf("[pool] subscribe document.uploaded error: %v", err)
	} else {
		log.Printf("[pool] subscribed to %s", sub1.Subject)
	}

	sub2, err := nc.Subscribe("docs.process", handleMsg)
	if err != nil {
		log.Printf("[pool] subscribe docs.process error: %v", err)
	} else {
		log.Printf("[pool] subscribed to %s", sub2.Subject)
	}
}
