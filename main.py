import sys
import dxcam
import cv2
from PyQt5.QtWidgets import (
    QApplication, QWidget, QPushButton, QLabel, QVBoxLayout, QHBoxLayout, 
    QScrollArea, QMessageBox, QDialog, QDialogButtonBox
)
from PyQt5.QtGui import QPixmap, QImage
from PyQt5.QtCore import QTimer, Qt
from collections import deque
from datetime import datetime
import os
import uuid

class FrameCard(QWidget):
    """Individual frame card with checkbox for selection."""
    def __init__(self, frame_id, pixmap, parent=None):
        super().__init__(parent)
        self.frame_id = frame_id
        self.selected = False
        
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        
        # Frame preview
        self.image_label = QLabel()
        self.image_label.setPixmap(pixmap)
        self.image_label.setScaledContents(False)
        self.image_label.setAlignment(Qt.AlignCenter)
        
        # Selection button
        self.select_btn = QPushButton("Select")
        self.select_btn.setCheckable(True)
        self.select_btn.clicked.connect(self.toggle_selection)
        
        layout.addWidget(self.image_label)
        layout.addWidget(self.select_btn)
        
        self.setLayout(layout)
        self.setStyleSheet("QWidget { border: 2px solid #ccc; border-radius: 5px; }")
        
    def toggle_selection(self):
        self.selected = self.select_btn.isChecked()
        if self.selected:
            self.setStyleSheet("QWidget { border: 3px solid #4CAF50; border-radius: 5px; background-color: #e8f5e9; }")
            self.select_btn.setText("Selected ✓")
        else:
            self.setStyleSheet("QWidget { border: 2px solid #ccc; border-radius: 5px; }")
            self.select_btn.setText("Select")


class CaptureApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Game Screenshot Capture")
        self.setGeometry(100, 100, 1000, 700)

        # UI Elements - Capture Phase
        self.start_button = QPushButton("Start Capture")
        self.stop_button = QPushButton("Stop Capture")
        self.stop_button.setEnabled(False)
        self.info_label = QLabel("Press 'Start Capture' after opening the game.")
        self.fps_label = QLabel("FPS: 0 | Buffered: 0")
        
        # UI Elements - Selection Phase
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.scroll_content = QWidget()
        self.scroll_layout = QHBoxLayout()
        self.scroll_content.setLayout(self.scroll_layout)
        self.scroll_area.setWidget(self.scroll_content)
        self.scroll_area.hide()
        
        self.save_button = QPushButton("Save Selected Frames")
        self.save_button.hide()
        self.save_button.clicked.connect(self.save_selected_frames)

        # Layout
        btn_layout = QHBoxLayout()
        btn_layout.addWidget(self.start_button)
        btn_layout.addWidget(self.stop_button)
        
        layout = QVBoxLayout()
        layout.addLayout(btn_layout)
        layout.addWidget(self.info_label)
        layout.addWidget(self.fps_label)
        layout.addWidget(self.scroll_area)
        layout.addWidget(self.save_button)
        self.setLayout(layout)

        # Capture system
        self.capture = None
        self.timer = QTimer()
        self.timer.timeout.connect(self.grab_frame)
        self.fps = 10  # 10 screenshots per second
        
        # Frame management with unique IDs
        self.temp_frames = deque()  # Stores ALL captured frames (n*10 total)
        self.frame_id_map = {}  # Maps UUID -> frame data
        self.frame_cards = []  # UI cards for selection
        self.selected_frames = []  # Frames marked for saving
        
        # Performance tracking
        self.frame_count = 0
        self.last_fps_update = datetime.now()
        self.current_fps = 0

        # Connections
        self.start_button.clicked.connect(self.start_capture)
        self.stop_button.clicked.connect(self.stop_capture)

        # Screen selection
        self.region = None

    def select_region(self):
        """Initialize full screen capture."""
        try:
            screen = QApplication.primaryScreen()
            size = screen.size()
            self.region = (0, 0, size.width(), size.height())
            self.capture = dxcam.create(region=self.region, output_idx=0)
            if self.capture is None:
                raise Exception("Failed to create DXCam capture")
            return True
        except Exception as e:
            QMessageBox.critical(self, "Capture Error", 
                               f"Failed to initialize screen capture:\n{str(e)}")
            return False

    def start_capture(self):
        """Start the capture loop."""
        if not self.select_region():
            return
        
        # Clear previous data
        self.temp_frames.clear()
        self.frame_id_map.clear()
        self.selected_frames.clear()
        
        self.timer.start(1000 // self.fps)
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.info_label.setText("🔴 Capturing screenshots... Click 'Stop Capture' when ready")
        self.frame_count = 0
        self.last_fps_update = datetime.now()

    def stop_capture(self):
        """Stop the capture loop and enter selection mode."""
        self.timer.stop()
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.info_label.setText("📸 Capture complete! Select frames you want to save:")
        
        # Cleanup DXCam resources
        if self.capture is not None:
            del self.capture
            self.capture = None
        
        # Show selection UI
        self.show_selection_ui()

    def grab_frame(self):
        """Capture a single frame and add to buffer."""
        frame = self.capture.grab()
        if frame is None:
            return

        # Dynamic resolution scaling (720-1080p range)
        frame_height, frame_width = frame.shape[0], frame.shape[1]
        capture_width = max(720, min(1080, frame_width))
        capture_height = max(720, min(1080, frame_height))

        if (frame_width, frame_height) != (capture_width, capture_height):
            frame = cv2.resize(frame, (capture_width, capture_height))

        # Generate unique ID for this frame
        frame_id = str(uuid.uuid4())
        
        # Store frame with unique ID
        self.frame_id_map[frame_id] = frame.copy()
        self.temp_frames.append(frame_id)

        # FPS tracking
        self.frame_count += 1
        now = datetime.now()
        elapsed = (now - self.last_fps_update).total_seconds()
        if elapsed >= 1.0:
            self.current_fps = self.frame_count / elapsed
            self.frame_count = 0
            self.last_fps_update = now
            self.fps_label.setText(
                f"FPS: {self.current_fps:.1f} | Buffered: {len(self.temp_frames)}"
            )

    def show_selection_ui(self):
        """Display all captured frames in a sliding window for selection."""
        # Clear previous cards
        for card in self.frame_cards:
            card.deleteLater()
        self.frame_cards.clear()
        
        # Create cards for each frame
        for frame_id in self.temp_frames:
            if frame_id in self.frame_id_map:
                frame = self.frame_id_map[frame_id]
                
                # Create preview (larger for selection)
                preview = cv2.resize(frame, (320, 180))
                preview_rgb = cv2.cvtColor(preview, cv2.COLOR_BGR2RGB)
                qimg = QImage(
                    preview_rgb.data, 
                    preview_rgb.shape[1], 
                    preview_rgb.shape[0], 
                    preview_rgb.strides[0], 
                    QImage.Format_RGB888
                )
                pixmap = QPixmap.fromImage(qimg)
                
                # Create card
                card = FrameCard(frame_id, pixmap)
                self.frame_cards.append(card)
                self.scroll_layout.addWidget(card)
        
        self.scroll_area.show()
        self.save_button.show()
        self.fps_label.setText(f"Total frames available: {len(self.temp_frames)}")

    def save_selected_frames(self):
        """Process selected frames and ask user what to do next."""
        # Collect selected frames
        newly_selected = []
        for card in self.frame_cards:
            if card.selected and card.frame_id in self.frame_id_map:
                newly_selected.append(card.frame_id)
        
        if not newly_selected:
            QMessageBox.information(self, "No Selection", 
                                   "Please select at least one frame to save.")
            return
        
        # Move selected frames from temp to selected list
        for frame_id in newly_selected:
            if frame_id in self.frame_id_map:
                self.selected_frames.append({
                    'id': frame_id,
                    'data': self.frame_id_map[frame_id]
                })
                # Remove from deque and map
                if frame_id in self.temp_frames:
                    self.temp_frames.remove(frame_id)
                del self.frame_id_map[frame_id]
        
        # Ask user: save more or quit
        dialog = QMessageBox()
        dialog.setWindowTitle("Continue Selection?")
        dialog.setText(f"{len(newly_selected)} frame(s) selected for saving.\n\n"
                      f"Total selected: {len(self.selected_frames)}\n"
                      f"Remaining in buffer: {len(self.temp_frames)}")
        dialog.setIcon(QMessageBox.Question)
        
        more_btn = dialog.addButton("Select More Frames", QMessageBox.ActionRole)
        quit_btn = dialog.addButton("Finish & Save All", QMessageBox.AcceptRole)
        
        dialog.exec_()
        
        if dialog.clickedButton() == more_btn:
            # Continue selection with remaining frames
            if len(self.temp_frames) > 0:
                self.show_selection_ui()
            else:
                QMessageBox.information(self, "No Frames Left", 
                                       "All frames have been selected. Saving now...")
                self.finalize_and_save()
        else:
            # Save everything and exit
            self.finalize_and_save()

    def finalize_and_save(self):
        """Save all selected frames and cleanup."""
        if not self.selected_frames:
            QMessageBox.information(self, "No Frames", 
                                   "No frames were selected. Nothing to save.")
            self.cleanup_and_reset()
            return
        
        # Save selected frames to disk
        save_dir = "selected_frames"
        if not os.path.exists(save_dir):
            os.makedirs(save_dir)
        
        saved_count = 0
        for frame_info in self.selected_frames:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]
            filename = os.path.join(save_dir, f"frame_{timestamp}_{saved_count}.png")
            
            try:
                cv2.imwrite(filename, frame_info['data'])
                saved_count += 1
            except Exception as e:
                QMessageBox.warning(self, "Save Error", 
                                   f"Failed to save a frame:\n{str(e)}")
        
        QMessageBox.information(self, "Save Complete", 
                               f"Successfully saved {saved_count} frame(s) to:\n{save_dir}")
        
        # Cleanup and reset
        self.cleanup_and_reset()

    def cleanup_and_reset(self):
        """Clear all data and reset UI."""
        # Empty deque and delete unselected frames
        self.temp_frames.clear()
        self.frame_id_map.clear()
        self.selected_frames.clear()
        
        # Clear UI
        for card in self.frame_cards:
            card.deleteLater()
        self.frame_cards.clear()
        
        self.scroll_area.hide()
        self.save_button.hide()
        
        # Reset buttons
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        
        self.info_label.setText("✅ Process complete! Press 'Start Capture' to capture again.")
        self.fps_label.setText("FPS: 0 | Buffered: 0")

    def closeEvent(self, event):
        """Cleanup on window close."""
        if self.capture is not None:
            del self.capture
        self.cleanup_and_reset()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CaptureApp()
    window.show()
    sys.exit(app.exec_())