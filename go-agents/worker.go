// file: go-agents/worker.go
package main

import (
	"encoding/json"
	"fmt"
	"math/rand"
	"time"

	"github.com/nats-io/nats.go"
)

type DocumentJob struct {
	ID   int    `json:"id"`
	Path string `json:"path"`
}

type ClassificationResult struct {
	ID         int     `json:"id"`
	Type       string  `json:"type"`
	Confidence float64 `json:"confidence"`
	Status     string  `json:"status"`
}

var docTypes = []string{"contract", "invoice", "report", "other"}

func worker(id int, jobs <-chan DocumentJob, results chan<- ClassificationResult) {
	for job := range jobs {
		delay := time.Duration(rand.Intn(3)+1) * 100 * time.Millisecond
		time.Sleep(delay)
		result := ClassificationResult{
			ID:         job.ID,
			Type:       docTypes[rand.Intn(len(docTypes))],
			Confidence: 0.85 + rand.Float64()*0.14,
			Status:     "classified",
		}
		fmt.Printf("[worker %d] classified doc %d as %s (%.2f)\n",
			id, result.ID, result.Type, result.Confidence)
		results <- result
	}
}

func StartWorkerPool(nc *nats.Conn, numWorkers int) {
	jobs := make(chan DocumentJob, 100)
	results := make(chan ClassificationResult, 100)

	for i := 0; i < numWorkers; i++ {
		go worker(i, jobs, results)
	}

	go func() {
		for res := range results {
			payload, err := json.Marshal(res)
			if err != nil {
				fmt.Printf("[pool] marshal error: %v\n", err)
				continue
			}
			if err := nc.Publish("docs.classified", payload); err != nil {
				fmt.Printf("[pool] publish error: %v\n", err)
			}
		}
	}()

	if _, err := nc.Subscribe("docs.process", func(m *nats.Msg) {
		var job DocumentJob
		if err := json.Unmarshal(m.Data, &job); err != nil {
			fmt.Printf("[pool] unmarshal error: %v\n", err)
			return
		}
		jobs <- job
	}); err != nil {
		fmt.Printf("[pool] subscribe error: %v\n", err)
	}
}
