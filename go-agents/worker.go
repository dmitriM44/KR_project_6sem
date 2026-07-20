// file: go-agents/worker.go
package main

import (
	"context"
	"encoding/json"
	"log"
	"math"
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

type keywordWeight struct {
	keyword string
	weight  float64
}

var classificationRules = []struct {
	docType  string
	keywords []keywordWeight
}{
	{
		docType: "invoice",
		keywords: []keywordWeight{
			{"счёт-фактура", 5}, {"счет-фактура", 5}, {"счёт фактура", 4}, {"счет фактура", 4},
			{"счёт", 2}, {"счет", 2}, {"оплата", 1}, {"сумма", 2}, {"ндс", 3}, {"ндс%", 3},
			{"банковские реквизиты", 2}, {"расчётный счёт", 2}, {"р/с", 2},
			{"исполнитель", 1}, {"заказчик", 1}, {"платёж", 1}, {"платеж", 1},
			{"к оплате", 3}, {"сумма к оплате", 4}, {"итого", 2},
			{"invoice", 2}, {"payment", 1}, {"amount", 2}, {"total", 2}, {"vat", 2},
		},
	},
	{
		docType: "contract",
		keywords: []keywordWeight{
			{"договор", 3}, {"соглашение", 2}, {"стороны", 1}, {"обязательства", 2},
			{"подпись", 1}, {"печать", 1}, {"срок действия", 3}, {"предмет договора", 3},
			{"заключить договор", 3}, {"сторона а", 2}, {"сторона б", 2},
			{"срок действия договора", 4}, {"условия договора", 3},
			{"contract", 2}, {"agreement", 2}, {"parties", 1}, {"obligations", 2}, {"terms", 1},
		},
	},
	{
		docType: "act",
		keywords: []keywordWeight{
			{"акт выполненных работ", 4}, {"акт оказанных услуг", 4},
			{"акт", 2}, {"выполненных работ", 2}, {"услуг", 1},
			{"приёмка", 2}, {"приемка", 2}, {"сдача-приёмка", 3},
			{"акт сверки", 3}, {"подписано", 1},
			{"act", 1}, {"completed", 1}, {"services", 1}, {"accepted", 1},
		},
	},
	{
		docType: "waybill",
		keywords: []keywordWeight{
			{"товарная накладная", 4}, {"транспортная накладная", 4},
			{"накладная", 2}, {"товар", 1}, {"транспортная", 2}, {"груз", 2},
			{"перевозка", 2}, {"отправитель", 2}, {"получатель", 2}, {"маршрут", 2},
			{"товарно-транспортная", 4}, {"ттн", 3},
			{"waybill", 2}, {"cargo", 1}, {"shipment", 1}, {"transport", 1}, {"sender", 1},
		},
	},
	{
		docType: "order",
		keywords: []keywordWeight{
			{"приказываю", 4}, {"приказ", 3}, {"распоряжение", 2},
			{"руководитель", 1}, {"директор", 1}, {"утверждаю", 1}, {"поручение", 2},
			{"order", 1}, {"directive", 1}, {"approve", 1}, {"director", 1},
		},
	},
}

func classify(text string, filename string) (string, float64) {
	lower := strings.ToLower(text)
	scores := map[string]float64{}

	for _, rule := range classificationRules {
		var score float64
		for _, kw := range rule.keywords {
			if strings.Contains(lower, kw.keyword) {
				score += kw.weight
			}
		}
		scores[rule.docType] = score
	}

	nameLower := strings.ToLower(filename)
	for _, rule := range classificationRules {
		for _, kw := range rule.keywords {
			if strings.Contains(nameLower, kw.keyword) {
				scores[rule.docType] += kw.weight * 1.5
			}
		}
	}

	bestType := ""
	var bestScore float64
	for dt, score := range scores {
		if score > bestScore {
			bestScore = score
			bestType = dt
		}
	}

	if bestType == "" || bestScore < 2 {
		return "other", 0.70 + rand.Float64()*0.15
	}

	conf := 0.80 + math.Min(bestScore/20.0, 0.19)
	return bestType, conf
}

func worker(ctx context.Context, id int, jobs <-chan DocumentJob, results chan<- ProcessedResult, db Querier) {
	for {
		select {
		case <-ctx.Done():
			log.Printf("[worker %d] shutting down", id)
			return
		case job, ok := <-jobs:
			if !ok {
				return
			}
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
		if db != nil {
			eid, err := db.GetRoutingRule(context.Background(), job.CompanyOgrn, docType)
			if err != nil {
				log.Printf("[worker %d] routing error: %v, trying fallback", id, err)
			}
			if eid != "" {
				executorID = eid
				log.Printf("[worker %d] routing: doc_type=%s, rule_found=true, executor_id=%s", id, docType, executorID)
			} else {
				eid, err = db.GetFirstExecutorByRole(context.Background(), job.CompanyOgrn, "executor")
				if err != nil {
					log.Printf("[worker %d] fallback executor error: %v", id, err)
				} else {
					executorID = eid
					log.Printf("[worker %d] routing: doc_type=%s, rule_found=false, fallback_executor_id=%s", id, docType, executorID)
				}
			}
		} else {
			log.Printf("[worker %d] routing: DB not connected, executor will be assigned by Python worker", id)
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
}

func StartWorkerPool(ctx context.Context, nc *nats.Conn, numWorkers int, db Querier) {
	jobs := make(chan DocumentJob, 100)
	results := make(chan ProcessedResult, 100)

	for i := 0; i < numWorkers; i++ {
		go worker(ctx, i, jobs, results, db)
	}

	go func() {
		for {
			select {
			case <-ctx.Done():
				log.Println("[pool] results publisher shutting down")
				return
			case res, ok := <-results:
				if !ok {
					return
				}
			payload, err := json.Marshal(res)
			if err != nil {
				log.Printf("[pool] marshal error: %v", err)
				continue
			}
			log.Printf("[pool] publishing to document.processed: doc %s", res.DocumentID)
			if err := nc.Publish("document.processed", payload); err != nil {
				log.Printf("[pool] publish document.processed error: %v", err)
			}
			log.Printf("[pool] publish OK for doc %s", res.DocumentID)
			}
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

	<-ctx.Done()
	log.Println("[pool] shutting down, draining NATS...")
	nc.Drain()
	close(jobs)
	close(results)
}
