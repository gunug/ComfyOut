document.addEventListener('DOMContentLoaded', () => {
    const workflowSelect = document.getElementById('workflow-select');
    const generateButton = document.getElementById('generate-button');
    const imageDisplay = document.getElementById('generated-image');
    const loadingSpinner = document.getElementById('loading-spinner');

    // --- Functions ---

    // Fetch workflows from the backend and populate the dropdown
    const populateWorkflows = async () => {
        try {
            const response = await fetch('/api/workflows');
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            const workflows = await response.json();
            
            workflowSelect.innerHTML = ''; // Clear existing options
            if (workflows.length === 0) {
                workflowSelect.innerHTML = '<option value="">No workflows found</option>';
                generateButton.disabled = true;
            } else {
                workflows.forEach(wf => {
                    const option = document.createElement('option');
                    option.value = wf;
                    option.textContent = wf;
                    workflowSelect.appendChild(option);
                });
                generateButton.disabled = false;
            }
        } catch (error) {
            console.error('Error fetching workflows:', error);
            alert('워크플로우 목록을 불러오는 데 실패했습니다.');
            workflowSelect.innerHTML = '<option value="">Error</option>';
            generateButton.disabled = true;
        }
    };

    // Handle the image generation process
    const handleGenerateClick = async () => {
        const selectedWorkflow = workflowSelect.value;
        if (!selectedWorkflow) {
            alert('워크플로우를 선택해주세요.');
            return;
        }

        // --- UI updates for loading ---
        generateButton.disabled = true;
        loadingSpinner.style.display = 'block';
        imageDisplay.style.display = 'none';

        try {
            const response = await fetch('/api/generate', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ workflow: selectedWorkflow }),
            });

            if (!response.ok) {
                const errorText = await response.text();
                throw new Error(`Generation failed: ${errorText}`);
            }

            const result = await response.json();
            
            if (result.image_data) {
                // Display the received image
                imageDisplay.src = `data:image/png;base64,${result.image_data}`;
                imageDisplay.style.display = 'block';
            } else {
                 throw new Error('No image data received from server.');
            }

        } catch (error) {
            console.error('Error during generation:', error);
            alert(`이미지 생성 중 오류가 발생했습니다: ${error.message}`);
        } finally {
            // --- UI updates to finish loading ---
            generateButton.disabled = false;
            loadingSpinner.style.display = 'none';
        }
    };

    // --- Event Listeners ---
    generateButton.addEventListener('click', handleGenerateClick);

    // --- Initial Load ---
    populateWorkflows();
});
