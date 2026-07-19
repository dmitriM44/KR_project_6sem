// file: go-agents/ocr.go
package main

import (
	"archive/zip"
	"fmt"
	"io"
	"log"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"unicode"
)

var textExtensions = map[string]bool{
	".txt": true, ".md": true, ".csv": true, ".log": true,
	".json": true, ".xml": true, ".html": true,
}

var imageExtensions = map[string]bool{
	".png": true, ".jpg": true, ".jpeg": true, ".tiff": true, ".tif": true, ".bmp": true,
}

var pdfExtensions = map[string]bool{
	".pdf": true,
}

var wordExtensions = map[string]bool{
	".doc": true, ".docx": true,
}

var russianStopWords = map[string]bool{
	"и": true, "в": true, "во": true, "не": true, "что": true, "он": true,
	"на": true, "я": true, "с": true, "со": true, "как": true, "а": true,
	"то": true, "все": true, "она": true, "так": true, "его": true, "но": true,
	"да": true, "ты": true, "к": true, "у": true, "же": true, "вы": true,
	"за": true, "бы": true, "по": true, "только": true, "её": true, "мне": true,
	"было": true, "вот": true, "от": true, "меня": true, "ещё": true, "нет": true,
	"о": true, "из": true, "ему": true, "теперь": true, "когда": true, "даже": true,
	"ну": true, "ли": true, "если": true, "уже": true, "или": true, "ни": true,
	"быть": true, "был": true, "него": true, "до": true, "вас": true, "нибудь": true,
	"опять": true, "уж": true, "вам": true, "ведь": true, "там": true, "потом": true,
	"себя": true, "ничего": true, "ей": true, "может": true, "они": true, "тут": true,
	"где": true, "есть": true, "надо": true, "ней": true, "для": true, "мы": true,
	"тебя": true, "их": true, "чем": true, "была": true, "сам": true, "чтоб": true,
	"без": true, "будто": true, "чего": true, "раз": true, "тоже": true, "себе": true,
	"под": true, "будет": true, "ж": true, "тогда": true, "кто": true, "этот": true,
	"того": true, "потому": true, "этого": true, "какой": true, "совсем": true,
	"ним": true, "здесь": true, "этом": true, 	"один": true, "почти": true,
	"мой": true, "тем": true, "чтобы": true, "нее": true, "сейчас": true,
	"были": true, "куда": true, "зачем": true, "всех": true, "никогда": true,
	"можно": true, "при": true, "наконец": true, "два": true, "об": true,
	"другой": true, "хоть": true, "после": true, "над": true, "больше": true,
	"тот": true, "через": true, "эти": true, "нас": true, "про": true,
	"всего": true, "них": true, "какая": true, "много": true, "разве": true,
	"три": true, "эту": true, "моя": true, "впрочем": true, "хорошо": true,
	"свою": true, "этой": true, "перед": true, "иногда": true, "лучше": true,
	"чуть": true, "том": true, "нельзя": true, "такой": true, "им": true,
	"более": true, "всегда": true, "конечно": true, "всю": true,
	"между": true,
}

var englishStopWords = map[string]bool{
	"the": true, "be": true, "to": true, "of": true, "and": true, "a": true,
	"in": true, "that": true, "have": true, "i": true, "it": true, "for": true,
	"not": true, "on": true, "with": true, "he": true, "as": true, "you": true,
	"do": true, "at": true, "this": true, "but": true, "his": true, "by": true,
	"from": true, "they": true, "we": true, "say": true, "her": true, "she": true,
	"or": true, "an": true, "will": true, "my": true, "one": true, "all": true,
	"would": true, "there": true, "their": true, "what": true, "so": true,
	"up": true, "out": true, "if": true, "about": true, "who": true, "get": true,
	"which": true, "go": true, "me": true, "when": true, "make": true, "can": true,
	"like": true, "time": true, "no": true, "just": true, "him": true, "know": true,
	"take": true, "people": true, "into": true, "year": true, "your": true,
	"good": true, "some": true, "could": true, "them": true, "see": true,
	"other": true, "than": true, "then": true, "now": true, "look": true,
	"only": true, "come": true, "its": true, "over": true, "think": true,
	"also": true, "back": true, "after": true, "use": true, "two": true,
	"how": true, "our": true, "work": true, "first": true, "well": true,
	"way": true, "even": true, "new": true, "want": true, "because": true,
	"any": true, "these": true, "give": true, "day": true,
	"us": true, "is": true, "are": true, "was": true, "were": true,
	"been": true, "being": true, "has": true, "had": true, "did": true,
	"does": true, "done": true, "am": true, "here": true, "where": true,
	"why": true, "very": true, "much": true, "such": true, "more": true,
	"most": true, "may": true, "must": true, "shall": true, "should": true,
}

func ExtractText(filePath string) string {
	ext := strings.ToLower(filepath.Ext(filePath))
	log.Printf("[OCR] reading file: %s (ext=%s)", filePath, ext)

	if textExtensions[ext] {
		return readTextFile(filePath)
	}

	if imageExtensions[ext] {
		return runTesseract(filePath)
	}

	if pdfExtensions[ext] {
		return extractPDFText(filePath)
	}

	if wordExtensions[ext] {
		return extractWordText(filePath, ext)
	}

	data, err := os.ReadFile(filePath)
	if err != nil {
		msg := fmt.Sprintf("[OCR] file read error for %s: %v", filepath.Base(filePath), err)
		log.Printf("[OCR] error: %s", msg)
		return msg
	}

	maxBytes := 4096
	if len(data) > maxBytes {
		data = data[:maxBytes]
	}

	log.Printf("[OCR] unknown ext %s, reading as text: %d bytes", ext, len(data))
	return string(data)
}

func readTextFile(filePath string) string {
	data, err := os.ReadFile(filePath)
	if err != nil {
		msg := fmt.Sprintf("[OCR] text read error for %s: %v", filepath.Base(filePath), err)
		log.Printf("[OCR] error: %s", msg)
		return msg
	}

	maxBytes := 8192
	if len(data) > maxBytes {
		data = data[:maxBytes]
	}

	log.Printf("[OCR] text file read OK: %d bytes", len(data))
	return string(data)
}

func runTesseract(filePath string) string {
	tesseractPath, err := exec.LookPath("tesseract")
	if err != nil {
		msg := fmt.Sprintf("[OCR] tesseract not installed, cannot OCR %s", filepath.Base(filePath))
		log.Printf("[OCR] warning: %s", msg)
		return readTextFile(filePath)
	}

	log.Printf("[OCR] tesseract found at: %s", tesseractPath)

	cmd := exec.Command("tesseract", filePath, "stdout", "-l", "rus+eng")
	output, err := cmd.CombinedOutput()
	if err != nil {
		msg := fmt.Sprintf("[OCR] tesseract error for %s: %v", filepath.Base(filePath), err)
		log.Printf("[OCR] error: %s", msg)
		return msg
	}

	text := strings.TrimSpace(string(output))
	log.Printf("[OCR] tesseract extracted %d chars from %s", len(text), filepath.Base(filePath))
	return text
}

func extractPDFText(filePath string) string {
	pdftoppmPath, err := exec.LookPath("pdftoppm")
	if err != nil {
		log.Printf("[OCR] pdftoppm not installed, trying tesseract on PDF directly")
		text := runTesseract(filePath)
		if !strings.Contains(text, "error") && !strings.Contains(text, "not installed") {
			return text
		}
		msg := fmt.Sprintf("[OCR] PDF processing unavailable for %s: install poppler-utils and tesseract-ocr", filepath.Base(filePath))
		log.Printf("[OCR] warning: %s", msg)
		return msg
	}

	tmpDir, err := os.MkdirTemp("", "docflow-pdf-*")
	if err != nil {
		return fmt.Sprintf("[OCR] temp dir error: %v", err)
	}
	defer os.RemoveAll(tmpDir)

	prefix := filepath.Join(tmpDir, "page")
	cmd := exec.Command(pdftoppmPath, "-png", "-r", "300", filePath, prefix)
	if err := cmd.Run(); err != nil {
		return fmt.Sprintf("[OCR] pdftoppm error for %s: %v", filepath.Base(filePath), err)
	}

	entries, err := os.ReadDir(tmpDir)
	if err != nil {
		return fmt.Sprintf("[OCR] read dir error: %v", err)
	}

	var allText strings.Builder
	for _, entry := range entries {
		if entry.IsDir() {
			continue
		}
		pagePath := filepath.Join(tmpDir, entry.Name())
		pageText := runTesseract(pagePath)
		allText.WriteString(pageText)
		allText.WriteString("\n")
	}

	text := strings.TrimSpace(allText.String())
	log.Printf("[OCR] PDF extracted %d chars total from %s", len(text), filepath.Base(filePath))
	return text
}

func extractWordText(filePath string, ext string) string {
	if ext == ".docx" {
		text := extractDocxText(filePath)
		if text != "" {
			return text
		}
	}

	data, err := os.ReadFile(filePath)
	if err != nil {
		msg := fmt.Sprintf("[OCR] Word read error for %s: %v", filepath.Base(filePath), err)
		log.Printf("[OCR] error: %s", msg)
		return msg
	}

	maxBytes := 4096
	if len(data) > maxBytes {
		data = data[:maxBytes]
	}

	log.Printf("[OCR] Word file %s read as binary: %d bytes (full parsing not available)", filepath.Base(filePath), len(data))
	return string(data)
}

func extractDocxText(filePath string) string {
	r, err := zip.OpenReader(filePath)
	if err != nil {
		log.Printf("[OCR] cannot open .docx as zip: %v", err)
		return ""
	}
	defer r.Close()

	for _, f := range r.File {
		if f.Name == "word/document.xml" {
			rc, err := f.Open()
			if err != nil {
				log.Printf("[OCR] cannot open word/document.xml: %v", err)
				return ""
			}
			defer rc.Close()

			data, err := io.ReadAll(rc)
			if err != nil {
				log.Printf("[OCR] cannot read word/document.xml: %v", err)
				return ""
			}

			xmlContent := string(data)
			var text strings.Builder
			inTag := false
			for _, r := range xmlContent {
				if r == '<' {
					inTag = true
					continue
				}
				if r == '>' {
					inTag = false
					continue
				}
				if !inTag {
					text.WriteRune(r)
				}
			}

			result := strings.TrimSpace(text.String())
			log.Printf("[OCR] .docx extracted %d chars from word/document.xml", len(result))
			return result
		}
	}

	log.Printf("[OCR] .docx: word/document.xml not found, falling back to binary read")
	return ""
}

func ExtractKeywords(text string) string {
	lower := strings.ToLower(text)

	var words []string
	var current strings.Builder

	for _, r := range lower {
		if unicode.IsLetter(r) || unicode.IsDigit(r) {
			current.WriteRune(r)
		} else {
			if current.Len() > 0 {
				word := current.String()
				if len(word) > 2 && !russianStopWords[word] && !englishStopWords[word] {
					words = append(words, word)
				}
				current.Reset()
			}
		}
	}
	if current.Len() > 0 {
		word := current.String()
		if len(word) > 2 && !russianStopWords[word] && !englishStopWords[word] {
			words = append(words, word)
		}
	}

	freq := map[string]int{}
	for _, w := range words {
		freq[w]++
	}

	type wordFreq struct {
		word  string
		count int
	}

	var sorted []wordFreq
	for w, c := range freq {
		sorted = append(sorted, wordFreq{w, c})
	}
	sort.Slice(sorted, func(i, j int) bool {
		return sorted[i].count > sorted[j].count
	})

	limit := 20
	if len(sorted) < limit {
		limit = len(sorted)
	}

	var result []string
	for i := 0; i < limit; i++ {
		result = append(result, sorted[i].word)
	}

	return strings.Join(result, ", ")
}
