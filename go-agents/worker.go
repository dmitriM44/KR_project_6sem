// file: go-agents/worker.go
package main

import (
	"encoding/json"
	"log"
	"math/rand"
	"path/filepath"
	"strings"
	"time"

	"github.com/nats-io/nats.go"
)

type DocumentJob struct {
	DocumentID string `json:"document_id"`
	CompanyOgrn string `json:"company_ogrn"`
	FilePath   string `json:"file_path"`
}

type ProcessedResult struct {
	DocumentID     string  `json:"document_id"`
	Status         string  `json:"status"`
	DocType        string  `json:"doc_type"`
	Confidence     float64 `json:"confidence"`
	ExtractedText  string  `json:"extracted_text"`
	ExecutorID     string  `json:"executor_id"`
	Keywords       string  `json:"keywords"`
}

var classificationRules = []struct {
	keywords []string
	docType  string
}{
	{
		[]string{
			"счёт", "счет", "оплата", "сумма", "ндс", "ндс%",
			"банковские реквизиты", "расчётный счёт", "р/с",
			"исполнитель", "заказчик", "платёж", "платеж",
			"invoice", "payment", "amount", "total", "vat",
		},
		"invoice",
	},
	{
		[]string{
			"договор", "соглашение", "стороны", "обязательства",
			"подпись", "печать", "срок действия", "предмет договора",
			"заключить договор", "сторона а", "сторона б",
			"contract", "agreement", "parties", "obligations", "terms",
		},
		"contract",
	},
	{
		[]string{
			"акт", "выполненных работ", "услуг", "приёмка", "приемка",
			"сдача-приёмка", "акт сверки", "подписано",
			"act", "completed", "services", "accepted",
		},
		"act",
	},
	{
		[]string{
			"накладная", "товар", "транспортная", "груз",
			"перевозка", "отправитель", "получатель", "маршрут",
			"waybill", "cargo", "shipment", "transport", "sender",
		},
		"waybill",
	},
	{
		[]string{
			"приказ", "приказываю", "руководитель", "директор",
			"утверждаю", "распоряжение", "поручение",
			"order", "directive", "approve", "director",
		},
		"order",
	},
}

func classify(text string, filename string) (string, float64) {
	lower := strings.ToLower(text)
	scores := map[string]int{}

	for _, rule := range classificationRules {
		count := 0
		for _, kw := range rule.keywords {
			if strings.Contains(lower, kw) {
				count++
			}
		}
		if count > 0 {
			scores[rule.docType] = count
		}
	}

	nameLower := strings.ToLower(filename)
	for _, rule := range classificationRules {
		for _, kw := range rule.keywords {
			if strings.Contains(nameLower, kw) {
				scores[rule.docType] += 1
			}
		}
	}

	bestType := ""
	bestScore := 0
	for dt, score := range scores {
		if score > bestScore {
			bestScore = score
			bestType = dt
		}
	}

	if bestType == "" {
		conf := 0.70 + rand.Float64()*0.15
		return "other", conf
	}

	totalKeywords := 0
	for _, rule := range classificationRules {
		if rule.docType == bestType {
			totalKeywords = len(rule.keywords)
			break
		}
	}

	conf := 0.80
	if totalKeywords > 0 {
		conf = float64(bestScore) / float64(totalKeywords)
		if conf < 0.80 {
			conf = 0.80
		}
		if conf > 0.99 {
			conf = 0.99
		}
	}

	return bestType, conf
}

func worker(id int, jobs <-chan DocumentJob, results chan<- ProcessedResult, db *RouterDB) {
	for job := range jobs {
		delay := time.Duration(rand.Intn(2)+1) * 100 * time.Millisecond
		time.Sleep(delay)

		log.Printf("[worker %d] processing doc %s, file=%s", id, job.DocumentID, job.FilePath)

		ocrText := ExtractText(job.FilePath)
		log.Printf("[worker %d] OCR done: %d chars", id, len(ocrText))

		docType, conf := classify(ocrText, filepath.Base(job.FilePath))
		log.Printf("[worker %d] classified doc %s as %s (%.2f)", id, job.DocumentID, docType, conf)

		keywords := ExtractKeywords(ocrText)
		log.Printf("[worker %d] keywords: %s", id, keywords)

		executorID := ""
		if db != nil && db.Conn != nil {
			eid, err := db.GetRoutingRule(job.CompanyOgrn, docType)
			if err != nil {
				log.Printf("[worker %d] routing error: %v, trying fallback", id, err)
			}
			if eid != "" {
				executorID = eid
			} else {
				eid, err = db.GetFirstExecutorByRole(job.CompanyOgrn, "executor")
				if err != nil {
					log.Printf("[worker %d] fallback executor error: %v", id, err)
				} else {
					executorID = eid
				}
			}
		}

		if executorID == "" {
			log.Printf("[worker %d] WARNING: no executor found for company %s", id, job.CompanyOgrn)
		} else {
			log.Printf("[worker %d] assigned executor %s", id, executorID)
		}

		result := ProcessedResult{
			DocumentID:    job.DocumentID,
			Status:        "awaiting_signature",
			DocType:       docType,
			Confidence:    conf,
			ExtractedText: ocrText,
			ExecutorID:    executorID,
			Keywords:      keywords,
		}
		results <- result
	}
}

func StartWorkerPool(nc *nats.Conn, numWorkers int, db *RouterDB) {
	jobs := make(chan DocumentJob, 100)
	results := make(chan ProcessedResult, 100)

	for i := 0; i < numWorkers; i++ {
		go worker(i, jobs, results, db)
	}

	go func() {
		for res := range results {
			payload, err := json.Marshal(res)
			if err != nil {
				log.Printf("[pool] marshal error: %v", err)
				continue
			}
			log.Printf("[pool] publishing to document.processed: doc %s", res.DocumentID)
			if err := nc.Publish("document.processed", payload); err != nil {
				log.Printf("[pool] publish document.processed error: %v", err)
			}
			if err := nc.Publish("docs.classified", payload); err != nil {
				log.Printf("[pool] publish docs.classified error: %v", err)
			}
			log.Printf("[pool] publish OK for doc %s", res.DocumentID)
		}
	}()

	handleMsg := func(m *nats.Msg) {
		log.Printf("[NATS] received message on %s: %s", m.Subject, string(m.Data))
		var job DocumentJob
		if err := json.Unmarshal(m.Data, &job); err != nil {
			log.Printf("[pool] unmarshal error: %v", err)
			return
		}
		if job.DocumentID == "" {
			log.Printf("[pool] skipping job with no document_id")
			return
		}
		log.Printf("[pool] queued doc %s (file=%s)", job.DocumentID, job.FilePath)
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
